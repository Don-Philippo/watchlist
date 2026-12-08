# Don Philippos Watchlist

Watchlist für Filme und Serien. Aus deinen Notizen schreibt Claude auf Knopfdruck einen Review-Entwurf im Stil von don-philippo.de und legt ihn als Entwurf in WordPress an.

**Stack:** FastAPI + Jinja-Templates · Postgres (Railway) · TMDb · Claude (Anthropic API) · WordPress-REST-API · Hosting auf Railway

## Ablauf

1. **Suchen & hinzufügen:** Titel eingeben, TMDb-Treffer auswählen. Die App speichert Stammdaten, Inhaltsangabe, Poster, IMDb-ID, Trailer (TMDb-Videos, deutsch bevorzugt) und schlägt Streaming-Anbieter in Deutschland als Tags vor.
2. **Notizen:** Wertung 1–10, Highlight, Kritik, eigene Notizen. Zum Abschluss „Speichern & abhaken“.
3. **Review erzeugen:** Der Button schickt Notizen und TMDb-Daten an Claude. Als Stilvorlage dienen die zwei neuesten Beiträge aus der Film-Kategorie des Blogs. Das Ergebnis wird angezeigt und als **Entwurf** an WordPress geschickt. Wertung, Trailer- und IMDb-Link hängt die App ans Ende an. Wer neu erzeugt, aktualisiert denselben Entwurf, solange er noch nicht veröffentlicht ist.

## Umgebungsvariablen

| Variable | Pflicht | Beschreibung |
|---|---|---|
| `APP_PASSWORD` | ja | Passwort für den Login |
| `TMDB_API_KEY` | ja | TMDb v3-API-Key oder v4-Lesetoken |
| `ANTHROPIC_API_KEY` | ja | Claude-API-Key |
| `DATABASE_URL` | auto | Setzt Railway über die Referenz auf den Postgres-Dienst. Lokal: SQLite |
| `WP_URL` | für Export | z. B. `https://don-philippo.de` |
| `WP_USER` | für Export | WordPress-Benutzername |
| `WP_APP_PASSWORD` | für Export | Anwendungspasswort (WordPress → Benutzer → Profil → Anwendungspasswörter) |
| `WP_CATEGORY_ID` | optional | ID der Kategorie „Filme & Serien“. Wird für Entwürfe und Stilvorlagen genutzt |
| `ANTHROPIC_MODEL` | optional | Standard: `claude-sonnet-5-5` |
| `SESSION_SECRET` | optional | Wird sonst aus `APP_PASSWORD` abgeleitet |

## Lokal starten

```bash
pip install -r requirements.txt
export APP_PASSWORD=test TMDB_API_KEY=… ANTHROPIC_API_KEY=…
uvicorn app.main:app --reload
```
