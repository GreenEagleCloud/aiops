# Ticketcorner MCP Server

A small MCP server that returns Ticketcorner events per day, for a date range, or for the next weekend.
The summarizer agent connects to it via ADK's `McpToolset` (Streamable HTTP).

## Tools

| Tool | What it does | Example question |
|---|---|---|
| `events_wochenende` | Next weekend (Fri–Sun, or Sat–Sun), grouped per day | "Was läuft nächstes Wochenende in Zürich?" |
| `events_am_tag` | All events on one day, sorted by time | "Was läuft morgen in Bern?" |
| `events_zeitraum` | Several days, grouped per day (max. 31) | "Konzerte in Basel die nächsten 7 Tage" |

Filters: `stadt`, `kategorie` (e.g. Konzerte, Sport, Comedy, Musical & Show), `suchbegriff`, `nur_verfuegbar`.
Dates: `heute`, `morgen`, `übermorgen`, weekday (`samstag`), `2026-12-24`, `24.12.2026` or `24.12.`

"Next weekend": Mon–Thu → the coming weekend; Fri–Sun → the running weekend from today on.
`wochen_spaeter=1` gives the weekend after that.

## Run

```bash
# Locally over HTTP (what the ADK agent uses) → http://localhost:8001/mcp
MCP_TRANSPORT=streamable-http uv run python mcp_servers/ticketcorner/ticketcorner_mcp.py

# With Docker
docker build -t ticketcorner-mcp mcp_servers/ticketcorner
docker run --rm -p 8001:8001 ticketcorner-mcp

# Over stdio (Claude Desktop / Claude Code)
claude mcp add ticketcorner -- python3 /PATH/TO/ticketcorner_mcp.py
```

Then set `TICKETCORNER_MCP_URL=http://localhost:8001/mcp` in the app's `.env` (this is also the default).
If the server is not running, the summarizer agent still works, just without the event tools.

### Cloud Run

```bash
gcloud run deploy ticketcorner-mcp --source mcp_servers/ticketcorner --region europe-west3 --no-allow-unauthenticated
```

Set `TICKETCORNER_MCP_URL=https://<service-url>/mcp` on the agent service. With
`--no-allow-unauthenticated` the agent's service account needs `roles/run.invoker` on the MCP service
and the request needs an ID token. Not implemented yet.

## Data source and configuration

Ticketcorner has no official API. The server queries the public search endpoint
`public-api.eventim.com/websearch/search/api/exploration/v1/products`, which the Eventim
websites also use to load their event lists. It is undocumented and can change without notice.
It is also protected by Akamai bot protection, which may answer server requests with
**"Access Denied"**. The tools then return `Fehler beim Abrufen: HTTP Error 403`.

Environment variables (all optional):

| Variable | Default | Purpose |
|---|---|---|
| `TC_WEB_ID` | `web__ticketcorner-ch` | Ticketcorner shop ID |
| `TC_LANGUAGE` | `de` | `de`, `fr`, `it`, `en` |
| `TC_RETAIL_PARTNER` | empty | optional partner code |
| `TC_API_URL` | see above | endpoint |
| `MCP_TRANSPORT` | `stdio` (`streamable-http` in Docker) | transport |
| `HOST` / `PORT` | `0.0.0.0` / `8001` | HTTP bind address (Cloud Run sets `PORT`) |

**If no events come back:** open ticketcorner.ch in the browser, then DevTools
(F12 → Network). Filter for `public-api.eventim.com` and run a search on the site.
Copy the values of `webId` and `retail_partner` from that request into the environment variables.

## Notes

- Read-only and for personal use. Respect Ticketcorner's terms of use and don't poll the API every second.
- The API returns at most 50 results per page; the server loads up to 10 pages.
