"""TMDb: Suche, Details, Trailer, IMDb-ID und Streaming-Anbieter."""
import os

import httpx

BASE = "https://api.themoviedb.org/3"


def _client() -> httpx.Client:
    key = os.environ.get("TMDB_API_KEY", "").strip()
    headers = {"accept": "application/json"}
    params = {}
    # v4-Lesetoken (lang, JWT) als Bearer, v3-Key (32 Zeichen) als Query-Parameter
    if len(key) > 40:
        headers["Authorization"] = f"Bearer {key}"
    else:
        params["api_key"] = key
    return httpx.Client(base_url=BASE, headers=headers, params=params, timeout=15)


def search(query: str) -> list[dict]:
    with _client() as c:
        r = c.get("/search/multi", params={"query": query, "language": "de-DE", "include_adult": "false"})
        r.raise_for_status()
    results = []
    for x in r.json().get("results", []):
        if x.get("media_type") not in ("movie", "tv"):
            continue
        date = x.get("release_date") or x.get("first_air_date") or ""
        results.append({
            "tmdb_id": x["id"],
            "media_type": x["media_type"],
            "title": x.get("title") or x.get("name"),
            "original_title": x.get("original_title") or x.get("original_name"),
            "year": date[:4] or None,
            "poster_path": x.get("poster_path"),
            "overview": (x.get("overview") or "")[:220],
        })
    return results


def _pick_trailer(videos: list[dict]) -> str | None:
    yt = [v for v in videos if v.get("site") == "YouTube"]

    def score(v):
        return (
            v.get("iso_639_1") == "de",
            v.get("type") == "Trailer",
            v.get("official", False),
            v.get("type") == "Teaser",
        )

    yt = [v for v in yt if v.get("type") in ("Trailer", "Teaser")]
    if not yt:
        return None
    best = max(yt, key=score)
    return f"https://www.youtube.com/watch?v={best['key']}"


def details(media_type: str, tmdb_id: int) -> dict:
    if media_type not in ("movie", "tv"):
        raise ValueError("media_type")
    with _client() as c:
        r = c.get(
            f"/{media_type}/{tmdb_id}",
            params={
                "language": "de-DE",
                "append_to_response": "videos,external_ids,watch/providers,credits",
                "include_video_language": "de,en,null",
            },
        )
        r.raise_for_status()
        d = r.json()
        overview = d.get("overview") or ""
        if not overview:
            en = c.get(f"/{media_type}/{tmdb_id}", params={"language": "en-US"})
            if en.is_success:
                overview = en.json().get("overview") or ""

    date = d.get("release_date") or d.get("first_air_date") or ""
    imdb_id = d.get("imdb_id") or (d.get("external_ids") or {}).get("imdb_id")

    providers = ((d.get("watch/providers") or {}).get("results") or {}).get("DE") or {}
    tags = [p["provider_name"] for p in providers.get("flatrate", [])][:4]

    credit_parts = []
    if media_type == "movie":
        directors = [p["name"] for p in (d.get("credits") or {}).get("crew", []) if p.get("job") == "Director"]
        if directors:
            credit_parts.append("Regie: " + ", ".join(directors))
    else:
        creators = [p["name"] for p in d.get("created_by", [])]
        if creators:
            credit_parts.append("Creator: " + ", ".join(creators))
        if d.get("number_of_seasons"):
            credit_parts.append(f"Staffeln: {d['number_of_seasons']}")
    cast = [p["name"] for p in (d.get("credits") or {}).get("cast", [])[:5]]
    if cast:
        credit_parts.append("Mit: " + ", ".join(cast))

    return {
        "tmdb_id": d["id"],
        "media_type": media_type,
        "title": d.get("title") or d.get("name"),
        "original_title": d.get("original_title") or d.get("original_name"),
        "year": date[:4] or None,
        "imdb_id": imdb_id,
        "trailer_url": _pick_trailer((d.get("videos") or {}).get("results", [])),
        "poster_path": d.get("poster_path"),
        "overview": overview,
        "genres": [g["name"] for g in d.get("genres", [])],
        "credits": " · ".join(credit_parts) or None,
        "tags": tags,
    }
