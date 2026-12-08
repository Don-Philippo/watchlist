"""WordPress-REST-API: Stilbeispiele lesen und Review als Entwurf anlegen/aktualisieren."""
import html
import os
import re

import httpx


def _base() -> str | None:
    url = os.environ.get("WP_URL", "").strip().rstrip("/")
    return f"{url}/wp-json/wp/v2" if url else None


def configured() -> bool:
    return bool(_base() and os.environ.get("WP_USER") and os.environ.get("WP_APP_PASSWORD"))


def _auth():
    return (os.environ.get("WP_USER", ""), os.environ.get("WP_APP_PASSWORD", "").replace(" ", ""))


def _strip_html(s: str) -> str:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"</(p|h\d|li|div)>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n\n", s).strip()


def style_examples(limit: int = 2, max_chars: int = 3500) -> list[dict]:
    """Holt die neuesten veröffentlichten Beiträge aus der Film-Kategorie als Stilvorlage."""
    base = _base()
    if not base:
        return []
    params = {"per_page": limit, "status": "publish", "_fields": "title,content"}
    cat = os.environ.get("WP_CATEGORY_ID", "").strip()
    if cat:
        params["categories"] = cat
    try:
        r = httpx.get(f"{base}/posts", params=params, timeout=15)
        r.raise_for_status()
    except httpx.HTTPError:
        return []
    out = []
    for p in r.json():
        text = _strip_html(p.get("content", {}).get("rendered", ""))
        if len(text) > max_chars:
            text = text[:max_chars].rsplit(" ", 1)[0] + " […]"
        out.append({"title": _strip_html(p.get("title", {}).get("rendered", "")), "text": text})
    return out


def upsert_draft(title: str, content_html: str, post_id: int | None = None) -> dict:
    """Legt einen Entwurf an oder aktualisiert ihn (solange er noch Entwurf ist)."""
    base = _base()
    if not configured():
        raise RuntimeError("WordPress ist nicht konfiguriert (WP_URL, WP_USER, WP_APP_PASSWORD).")
    data = {"title": title, "content": content_html, "status": "draft"}
    cat = os.environ.get("WP_CATEGORY_ID", "").strip()
    if cat:
        data["categories"] = [int(cat)]
    with httpx.Client(auth=_auth(), timeout=30) as c:
        if post_id:
            existing = c.get(f"{base}/posts/{post_id}", params={"context": "edit", "_fields": "id,status"})
            if existing.is_success and existing.json().get("status") == "draft":
                r = c.post(f"{base}/posts/{post_id}", json=data)
                r.raise_for_status()
                return _result(r.json())
        r = c.post(f"{base}/posts", json=data)
        r.raise_for_status()
        return _result(r.json())


def _result(p: dict) -> dict:
    site = os.environ.get("WP_URL", "").strip().rstrip("/")
    return {"id": p["id"], "edit_url": f"{site}/wp-admin/post.php?post={p['id']}&action=edit"}
