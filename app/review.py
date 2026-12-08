"""Review-Entwurf mit Claude erzeugen."""
import html
import os
import re

import anthropic

from . import wordpress
from .db import Item

MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")

SYSTEM = """Du schreibst Film- und Serienkritiken für den Blog don-philippo.de („Don Philippos Sicht der Dinge“) – in der Ich-Form, als Phil selbst.

Stil:
- Persönlich, locker, mit trockenem Humor und Selbstironie, aber in der Sache kritisch-analytisch.
- Deutsch, wie gesprochen: kurze und lange Sätze im Wechsel, keine Floskeln, kein Werbesprech, keine Superlativ-Kaskaden.
- Kein Spoiler über den ersten Akt hinaus, außer die Notizen verlangen es ausdrücklich.
- Halte dich an die Fakten aus den Daten und an Phils Notizen. Erfinde keine Szenen, Zitate oder Details, die dort nicht stehen. Wo Wissen fehlt, bleib allgemein.
- Phils Notizen sind der Kern: seine Highlights, seine Kritik und seine Wertung bestimmen Ton und Urteil.

Aufbau:
1. Ein Einstieg, der neugierig macht, dann kurz zur Handlung.
2. Analyse: was funktioniert, was nicht (Regie, Schauspiel, Drehbuch, Tempo, Atmosphäre – je nachdem, was die Notizen hergeben).
3. Persönliches Fazit mit der Wertung.
Zwischenüberschriften (h2) sind erlaubt, aber kurz und pointiert. Länge: etwa 500–800 Wörter.

Ausgabeformat – exakt so, ohne weiteren Text drumherum:
<titel>Ein knackiger Blogtitel, gern mit Doppelpunkt oder Gedankenstrich-Untertitel</titel>
<text>Der Artikel als einfaches HTML: nur <p>, <h2>, <strong>, <em>, <ul>, <li>. Keine Links, keine Wertung am Ende (die setzt die App selbst).</text>"""


def _user_prompt(item: Item, examples: list[dict]) -> str:
    kind = "Film" if item.media_type == "movie" else "Serie"
    lines = [f"## {kind}: {item.title}" + (f" ({item.year})" if item.year else "")]
    if item.original_title and item.original_title != item.title:
        lines.append(f"Originaltitel: {item.original_title}")
    if item.genres:
        lines.append("Genres: " + ", ".join(item.genres))
    if item.credits:
        lines.append(item.credits)
    if item.tags:
        lines.append("Gesehen bei / verfügbar bei: " + ", ".join(item.tags))
    lines.append("\nInhaltsangabe (TMDb):\n" + (item.overview or "–"))
    lines.append("\n## Phils Notizen")
    lines.append(f"Wertung: {item.rating}/10" if item.rating else "Wertung: –")
    lines.append("Highlight: " + (item.highlight or "–"))
    lines.append("Nicht gefallen: " + (item.not_liked or "–"))
    lines.append("Eigene Notizen: " + (item.personal_notes or "–"))
    if examples:
        lines.append("\n## Stilvorlagen – so schreibt Phil (nur Ton und Rhythmus übernehmen, keine Inhalte):")
        for ex in examples:
            lines.append(f"\n<beispiel titel=\"{ex['title']}\">\n{ex['text']}\n</beispiel>")
    lines.append("\nSchreib jetzt die Kritik.")
    return "\n".join(lines)


def _footer(item: Item) -> str:
    parts = []
    if item.rating:
        parts.append(f"<p><strong>Wertung: {item.rating}/10</strong></p>")
    links = []
    if item.trailer_url:
        links.append(f'<a href="{html.escape(item.trailer_url)}" target="_blank" rel="noopener">Trailer ansehen</a>')
    if item.imdb_url:
        links.append(f'<a href="{html.escape(item.imdb_url)}" target="_blank" rel="noopener">{html.escape(item.title)} bei IMDb</a>')
    if links:
        parts.append("<p>" + " · ".join(links) + "</p>")
    return "\n".join(parts)


def generate(item: Item) -> tuple[str, str]:
    """Gibt (Titel, HTML inkl. Wertung und Links) zurück."""
    client = anthropic.Anthropic()
    examples = wordpress.style_examples()
    msg = client.messages.create(
        model=MODEL,
        max_tokens=4000,
        system=SYSTEM,
        messages=[{"role": "user", "content": _user_prompt(item, examples)}],
    )
    raw = "".join(b.text for b in msg.content if b.type == "text")
    t = re.search(r"<titel>(.*?)</titel>", raw, re.S)
    b = re.search(r"<text>(.*?)</text>", raw, re.S)
    title = (t.group(1).strip() if t else item.title)
    body = (b.group(1).strip() if b else raw.strip())
    return title, body + "\n" + _footer(item)
