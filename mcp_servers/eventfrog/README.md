# Eventfrog MCP Server

An MCP server for public events in Switzerland, based on the official
[Eventfrog Public API v1](https://docs.api.eventfrog.net/#publicapi-v1).
The Events agent and the Summarizer agent connect to it via ADK's `McpToolset` (Streamable HTTP).

## Tools

| Tool | What it does | Example question |
|---|---|---|
| `events_wochenende` | Next weekend (Fri–Sun, or Sat–Sun), grouped per day | "Was läuft nächstes Wochenende in Zürich?" |
| `events_am_tag` | All events on one day, sorted by time | "Was läuft morgen in Bern?" |
| `events_zeitraum` | Several days, grouped per day (max. 31) | "Konzerte in Basel die nächsten 7 Tage" |
| `kategorien` | Eventfrog categories (rubrics) with sub-categories | "Welche Kategorien gibt es?" |

Filters: `stadt`, `umkreis_km`, `kategorie`, `suchbegriff` (full-text), `nur_verfuegbar` (hide sold-out).
Dates: `heute`, `morgen`, `übermorgen`, weekday (`samstag`), `2026-12-24`, `24.12.2026` or `24.12.`

"Next weekend": Mon–Thu → the coming weekend; Fri–Sun → the running weekend from today on.
`wochen_spaeter=1` gives the weekend after. Cancelled events are left out.

**City filter.** The events endpoint has no city parameter. About 25 larger Swiss cities are
searched by coordinates within `umkreis_km` (default 10 km). Any other city name is matched
against the venue's city.

## API key

Create a key of type **Public API: Read** in Eventfrog: Settings → API keys → Create API key
([help](https://eventfrog.ch/en/help/organizer/settings/api/api-keys.html)). It needs a (free) Eventfrog account.
Put it in the `.env` in the repo root:

```bash
EVENTFROG_API_KEY=...
```

## Run

```bash
# With Docker (reads EVENTFROG_API_KEY from .env) → http://localhost:8001/mcp
docker compose up -d --build eventfrog-mcp

# Without Docker
MCP_TRANSPORT=streamable-http EVENTFROG_API_KEY=... uv run python mcp_servers/eventfrog/eventfrog_mcp.py

# Over stdio (Claude Code)
claude mcp add eventfrog -e EVENTFROG_API_KEY=... -- python3 /PATH/TO/eventfrog_mcp.py
```

The agents reach it via `EVENTS_MCP_URL=http://localhost:8001/mcp` (the default).

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `EVENTFROG_API_KEY` | – (required) | Public API key, sent as Bearer token |
| `EVENTFROG_LANGUAGE` | `de` | Language of titles (`de`, `fr`, `it`, `en`) |
| `EVENTFROG_COUNTRY` | `CH` | ISO country code |
| `EVENTFROG_RADIUS_KM` | `10` | Default search radius around a city |
| `EVENTFROG_API_URL` | `https://api.eventfrog.net/public/v1` | Endpoint (e.g. for tests) |
| `MCP_TRANSPORT` | `stdio` (`streamable-http` in Docker) | Transport |
| `HOST` / `PORT` | `0.0.0.0` / `8001` | HTTP bind address (Cloud Run sets `PORT`) |

## API terms and limits

- The API is rate-limited. Identical queries are cached for 10 minutes and categories for 24 hours.
  Venues are fetched 100 at a time, as the API docs recommend.
- The API docs forbid hotlinking images. This server returns no images, only facts and the Eventfrog link.
