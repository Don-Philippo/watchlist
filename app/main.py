import hashlib
import hmac
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from starlette.middleware.sessions import SessionMiddleware

from . import review, tmdb, wordpress
from .db import Item, SessionLocal, init_db, now_utc

log = logging.getLogger("watchlist")
HERE = Path(__file__).parent

APP_PASSWORD = os.environ.get("APP_PASSWORD", "")
SESSION_SECRET = os.environ.get("SESSION_SECRET") or hashlib.sha256(
    ("watchlist-session:" + APP_PASSWORD).encode()
).hexdigest()

@asynccontextmanager
async def lifespan(_app):
    init_db()
    yield


app = FastAPI(title="Don Philippo Watchlist", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")

PUBLIC = ("/login", "/static", "/health")


@app.middleware("http")
async def require_login(request: Request, call_next):
    if not request.url.path.startswith(PUBLIC) and not request.session.get("ok"):
        return RedirectResponse("/login", status_code=303)
    return await call_next(request)


# SessionMiddleware muss außen liegen, damit require_login request.session lesen kann
app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    max_age=60 * 60 * 24 * 60,
    same_site="lax",
    https_only=os.environ.get("RAILWAY_ENVIRONMENT") is not None,
)


def flash(request: Request, msg: str, kind: str = "ok") -> None:
    request.session.setdefault("flash", []).append({"msg": msg, "kind": kind})


def render(request: Request, name: str, **ctx) -> HTMLResponse:
    messages = request.session.pop("flash", [])
    return templates.TemplateResponse(
        request, name, {"messages": messages, "wp_configured": wordpress.configured(), **ctx}
    )


def _clean(s: str | None) -> str | None:
    s = (s or "").strip()
    return s or None


# --- Login -----------------------------------------------------------------

@app.get("/health")
def health():
    return PlainTextResponse("ok")


@app.get("/login")
def login_form(request: Request):
    return render(request, "login.html")


@app.post("/login")
def login(request: Request, password: str = Form(...)):
    if APP_PASSWORD and hmac.compare_digest(password, APP_PASSWORD):
        request.session["ok"] = True
        return RedirectResponse("/", status_code=303)
    flash(request, "Falsches Passwort." if APP_PASSWORD else "APP_PASSWORD ist nicht gesetzt.", "error")
    return RedirectResponse("/login", status_code=303)


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


# --- Watchlist & Suche -------------------------------------------------------

@app.get("/")
def index(request: Request, tab: str = "open", q: str = ""):
    tab = "completed" if tab == "completed" else "open"
    with SessionLocal() as db:
        order = Item.completed_at.desc() if tab == "completed" else Item.created_at.desc()
        items = db.scalars(select(Item).where(Item.status == tab).order_by(order)).all()
        counts = {
            s: db.query(Item).filter(Item.status == s).count() for s in ("open", "completed")
        }
        existing = {(i.media_type, i.tmdb_id): i.id for i in db.scalars(select(Item)).all()}
    results, error = [], None
    if q.strip():
        try:
            results = tmdb.search(q.strip())
        except httpx.HTTPError as e:
            log.exception("TMDb-Suche fehlgeschlagen")
            error = f"TMDb-Suche fehlgeschlagen: {e}"
    return render(
        request, "index.html", items=items, tab=tab, q=q, results=results,
        search_error=error, existing=existing, counts=counts,
    )


@app.post("/add")
def add(request: Request, media_type: str = Form(...), tmdb_id: int = Form(...)):
    with SessionLocal() as db:
        dup = db.scalar(select(Item).where(Item.media_type == media_type, Item.tmdb_id == tmdb_id))
        if dup:
            return RedirectResponse(f"/items/{dup.id}", status_code=303)
        try:
            d = tmdb.details(media_type, tmdb_id)
        except (httpx.HTTPError, ValueError) as e:
            flash(request, f"Konnte Details nicht laden: {e}", "error")
            return RedirectResponse("/", status_code=303)
        item = Item(**d, status="open")
        db.add(item)
        db.commit()
        msg = f"„{item.title}“ steht auf der Watchlist."
        if not item.trailer_url:
            msg += " Kein Trailer gefunden – du kannst den Link unten selbst eintragen."
        flash(request, msg)
        return RedirectResponse(f"/items/{item.id}", status_code=303)


# --- Detail, Notizen, Review ------------------------------------------------

def _get(db, item_id: int) -> Item | None:
    return db.get(Item, item_id)


@app.get("/items/{item_id}")
def detail(request: Request, item_id: int):
    with SessionLocal() as db:
        item = _get(db, item_id)
    if not item:
        return RedirectResponse("/", status_code=303)
    return render(request, "item.html", item=item)


@app.post("/items/{item_id}/notes")
def save_notes(
    request: Request,
    item_id: int,
    action: str = Form("save"),
    rating: str = Form(""),
    highlight: str = Form(""),
    not_liked: str = Form(""),
    personal_notes: str = Form(""),
    trailer_url: str = Form(""),
    tags: str = Form(""),
):
    with SessionLocal() as db:
        item = _get(db, item_id)
        if not item:
            return RedirectResponse("/", status_code=303)
        item.rating = int(rating) if rating.isdigit() and 1 <= int(rating) <= 10 else None
        item.highlight = _clean(highlight)
        item.not_liked = _clean(not_liked)
        item.personal_notes = _clean(personal_notes)
        item.trailer_url = _clean(trailer_url)
        item.tags = [t.strip() for t in tags.split(",") if t.strip()]
        if action == "complete":
            item.status, item.completed_at = "completed", now_utc()
            flash(request, "Abgehakt. Notizen gespeichert.")
        elif action == "reopen":
            item.status, item.completed_at = "open", None
            flash(request, "Wieder auf die Watchlist gesetzt.")
        else:
            flash(request, "Notizen gespeichert.")
        db.commit()
    return RedirectResponse(f"/items/{item_id}", status_code=303)


def _send_to_wp(request: Request, item: Item) -> None:
    if not wordpress.configured():
        item.wp_error = "WordPress ist nicht konfiguriert."
        flash(request, "Review erzeugt. WordPress ist noch nicht eingerichtet, deshalb wurde nichts gesendet.", "warn")
        return
    try:
        res = wordpress.upsert_draft(item.review_title or item.title, item.review_html or "", item.wp_post_id)
        item.wp_post_id, item.wp_edit_url, item.wp_error = res["id"], res["edit_url"], None
        flash(request, "Review liegt als Entwurf in WordPress.")
    except (httpx.HTTPError, RuntimeError) as e:
        detail = getattr(getattr(e, "response", None), "text", "") or str(e)
        item.wp_error = detail[:500]
        log.exception("WordPress-Export fehlgeschlagen")
        flash(request, f"WordPress-Export fehlgeschlagen: {detail[:200]}", "error")


@app.post("/items/{item_id}/review")
def generate_review(request: Request, item_id: int):
    with SessionLocal() as db:
        item = _get(db, item_id)
        if not item:
            return RedirectResponse("/", status_code=303)
        if not any([item.rating, item.highlight, item.not_liked, item.personal_notes]):
            flash(request, "Erst ein paar Notizen speichern, dann kann Claude daraus eine Review schreiben.", "warn")
            return RedirectResponse(f"/items/{item_id}", status_code=303)
        try:
            item.review_title, item.review_html = review.generate(item)
            item.review_generated_at = now_utc()
        except Exception as e:  # noqa: BLE001 – Fehler dem Nutzer zeigen statt 500
            log.exception("Review-Generierung fehlgeschlagen")
            flash(request, f"Claude konnte keine Review erzeugen: {e}", "error")
            return RedirectResponse(f"/items/{item_id}", status_code=303)
        _send_to_wp(request, item)
        db.commit()
    return RedirectResponse(f"/items/{item_id}#review", status_code=303)


@app.post("/items/{item_id}/review/save")
def save_review(
    request: Request,
    item_id: int,
    review_title: str = Form(""),
    review_html: str = Form(""),
    send: str = Form(""),
):
    with SessionLocal() as db:
        item = _get(db, item_id)
        if not item:
            return RedirectResponse("/", status_code=303)
        item.review_title = _clean(review_title) or item.title
        item.review_html = review_html
        if send:
            _send_to_wp(request, item)
        else:
            flash(request, "Review gespeichert.")
        db.commit()
    return RedirectResponse(f"/items/{item_id}#review", status_code=303)


@app.post("/items/{item_id}/delete")
def delete(request: Request, item_id: int):
    with SessionLocal() as db:
        item = _get(db, item_id)
        if item:
            db.delete(item)
            db.commit()
            flash(request, f"„{item.title}“ gelöscht.")
    return RedirectResponse("/", status_code=303)
