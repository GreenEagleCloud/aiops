"""
Ticketcorner MCP server – events per day / for the next weekend.

Uses the (unofficial, undocumented) search endpoint of CTS Eventim that the
Ticketcorner website itself uses to load its event lists.
Read-only, for personal use only. Respect Ticketcorner's terms of use.

Transports:
  stdio            python ticketcorner_mcp.py                      (Claude Desktop / Claude Code)
  streamable-http  MCP_TRANSPORT=streamable-http python ticketcorner_mcp.py
                   → http://<HOST>:<PORT>/mcp                       (Docker, Cloud Run, ADK agent)
"""

from __future__ import annotations

import asyncio
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

try:  # MCP Python SDK 2.x
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # MCP Python SDK 1.x
    from mcp.server.fastmcp import FastMCP

API_URL = os.getenv(
    "TC_API_URL",
    "https://public-api.eventim.com/websearch/search/api/exploration/v1/products",
)
# webId of the Ticketcorner shop. If queries come back empty: open ticketcorner.ch
# in the browser, open DevTools (Network), filter for "public-api.eventim.com"
# and copy the webId parameter from there.
WEB_ID = os.getenv("TC_WEB_ID", "web__ticketcorner-ch")
LANGUAGE = os.getenv("TC_LANGUAGE", "de")
RETAIL_PARTNER = os.getenv("TC_RETAIL_PARTNER", "")  # optional
TZ = ZoneInfo("Europe/Zurich")
PAGE_SIZE = 50  # API maximum
MAX_PAGES = 10
USER_AGENT = "Mozilla/5.0 (ticketcorner-mcp; personal use)"

mcp = FastMCP(
    "ticketcorner",
    instructions=(
        "Lists events from Ticketcorner (Switzerland). Use events_wochenende for "
        "weekend questions, events_am_tag for a single day and events_zeitraum for "
        "several days."
    ),
)


# ---------------------------------------------------------------- helpers

def today() -> date:
    return datetime.now(TZ).date()


def parse_day(value: str | None) -> date:
    """'heute', 'morgen', 'übermorgen', weekday or YYYY-MM-DD / DD.MM.YYYY / DD.MM."""
    now = today()
    if not value:
        return now
    v = value.strip().lower()
    words = {"heute": 0, "today": 0, "morgen": 1, "tomorrow": 1, "übermorgen": 2, "uebermorgen": 2}
    if v in words:
        return now + timedelta(days=words[v])
    weekdays = ["montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag"]
    if v in weekdays:
        return now + timedelta(days=(weekdays.index(v) - now.weekday()) % 7)
    if v.count(".") == 2 and v.endswith("."):  # 'DD.MM.' → next occurrence of that day
        d = datetime.strptime(f"{v}{now.year}", "%d.%m.%Y").date()
        return d if d >= now else d.replace(year=now.year + 1)
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    raise ValueError(
        f"Unbekanntes Datum: {value!r}. Erlaubt: heute, morgen, Wochentag, YYYY-MM-DD, DD.MM.YYYY"
    )


def weekend_range(weeks_ahead: int = 0, include_friday: bool = True) -> tuple[date, date]:
    """Return (first_day, sunday) of the current/upcoming weekend.

    Mon–Thu → the coming Fri/Sat–Sun. Fri–Sun → the running weekend, starting today
    (days already over are skipped). ``weeks_ahead=1`` → the weekend after that.
    """
    now = today()
    sunday = now + timedelta(days=(6 - now.weekday()) % 7) + timedelta(weeks=weeks_ahead)
    first = sunday - timedelta(days=2 if include_friday else 1)
    return max(first, now), sunday


def _get_json(params: list[tuple[str, str]]) -> dict:
    url = f"{API_URL}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _build_params(day_from: date, day_to: date, page: int, city: str | None,
                  category: str | None, search: str | None, only_available: bool) -> list[tuple[str, str]]:
    p = [
        ("webId", WEB_ID),
        ("language", LANGUAGE),
        ("page", str(page)),
        ("top", str(PAGE_SIZE)),
        ("sort", "DateAsc"),
        ("date_from", day_from.isoformat()),
        ("date_to", day_to.isoformat()),
    ]
    if RETAIL_PARTNER:
        p.append(("retail_partner", RETAIL_PARTNER))
    if city:
        p.append(("city_names", city))
    if category:
        p.append(("categories", category))
    if search:
        p.append(("search_term", search))
    if only_available:
        p.append(("in_stock", "true"))
    return p


def _simplify(prod: dict) -> dict:
    le = (prod.get("typeAttributes") or {}).get("liveEntertainment") or {}
    loc = le.get("location") or {}
    start_raw = le.get("startDate")
    start = None
    if start_raw:
        try:
            start = datetime.fromisoformat(start_raw.replace("Z", "+00:00")).astimezone(TZ)
        except ValueError:
            pass
    cats = [c.get("name") for c in prod.get("categories") or [] if c.get("name")]
    return {
        "name": prod.get("name"),
        "start": start,
        "venue": loc.get("name"),
        "city": loc.get("city"),
        "categories": cats,
        "available": prod.get("inStock"),
        "link": prod.get("link"),
    }


async def fetch_events(day_from: date, day_to: date, city=None, category=None,
                       search=None, only_available=False, limit=100) -> tuple[list[dict], int]:
    events: list[dict] = []
    total = 0
    for page in range(1, MAX_PAGES + 1):
        params = _build_params(day_from, day_to, page, city, category, search, only_available)
        data = await asyncio.to_thread(_get_json, params)
        total = data.get("totalResults", total) or total
        for prod in data.get("products") or []:
            ev = _simplify(prod)
            # Safety net in case the API ignores the date filter
            if ev["start"] and not (day_from <= ev["start"].date() <= day_to):
                continue
            events.append(ev)
        if len(events) >= limit or page >= (data.get("totalPages") or 1):
            break
    events.sort(key=lambda e: e["start"] or datetime.max.replace(tzinfo=TZ))
    return events[:limit], total


def _fmt_event(ev: dict) -> str:
    t = ev["start"].strftime("%H:%M") if ev["start"] else "--:--"
    where = ", ".join(x for x in (ev["venue"], ev["city"]) if x)
    cat = f" [{', '.join(ev['categories'][:2])}]" if ev["categories"] else ""
    sold = "" if ev["available"] in (True, None) else " (ausverkauft)"
    line = f"- {t}  {ev['name']}{cat} — {where}{sold}"
    if ev["link"]:
        line += f"\n  {ev['link']}"
    return line


WEEKDAY_DE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def _day_header(d: date, n: int) -> str:
    return f"## {WEEKDAY_DE[d.weekday()]}, {d.strftime('%d.%m.%Y')} — {n} Event(s)"


async def _range_report(title: str, start: date, end: date, stadt, kategorie,
                        suchbegriff, nur_verfuegbar, limit) -> str:
    """Fetch events for [start, end] and format them grouped by day."""
    events, total = await fetch_events(start, end, stadt, kategorie, suchbegriff, nur_verfuegbar, limit)
    by_day: dict[date, list[dict]] = defaultdict(list)
    for ev in events:
        if ev["start"]:
            by_day[ev["start"].date()].append(ev)
    out = [f"# {title} {start.strftime('%d.%m.')}–{end.strftime('%d.%m.%Y')}"
           + (f" in {stadt}" if stadt else "")]
    if total and total > len(events):
        out.append(f"(zeige {len(events)} von {total} Treffern – Filter verfeinern für mehr)")
    for i in range((end - start).days + 1):
        d = start + timedelta(days=i)
        evs = by_day.get(d, [])
        out.append("")
        out.append(_day_header(d, len(evs)))
        out += [_fmt_event(e) for e in evs] or ["- (keine)"]
    return "\n".join(out)


def _error_text(e: Exception) -> str:
    """Turn a fetch error into a message the agent can act on."""
    if isinstance(e, urllib.error.HTTPError) and e.code in (401, 403, 429):
        return (
            f"Fehler beim Abrufen: Ticketcorner blockiert den Zugriff (HTTP {e.code}, "
            "Bot-Schutz). Andere Filter helfen nicht. Die Datenquelle ist von diesem "
            "Server aus derzeit nicht erreichbar."
        )
    return f"Fehler beim Abrufen: {e}"


# ---------------------------------------------------------------- tools

@mcp.tool()
async def events_wochenende(
    stadt: str | None = None,
    kategorie: str | None = None,
    suchbegriff: str | None = None,
    nur_verfuegbar: bool = False,
    mit_freitag: bool = True,
    wochen_spaeter: int = 0,
    limit: int = 200,
) -> str:
    """Listet Ticketcorner-Events für das nächste Wochenende (Fr–So), gruppiert pro Tag.

    Mo–Do: das kommende Wochenende. Fr–So: das laufende Wochenende ab heute.

    Args:
        stadt: Optional, z.B. 'Zürich', 'Basel', 'Bern'.
        kategorie: Optional, z.B. 'Konzerte', 'Sport', 'Musical & Show', 'Comedy'.
        suchbegriff: Optional, Künstler oder Stichwort.
        nur_verfuegbar: Nur Events mit buchbaren Tickets.
        mit_freitag: Freitag zum Wochenende zählen (Standard: ja). Nein → nur Sa–So.
        wochen_spaeter: 0 = nächstes/laufendes Wochenende, 1 = das Wochenende danach, ...
        limit: Maximale Anzahl Events insgesamt.
    """
    try:
        start, end = weekend_range(max(0, int(wochen_spaeter)), mit_freitag)
        return await _range_report("Wochenende", start, end, stadt, kategorie,
                                   suchbegriff, nur_verfuegbar, limit)
    except Exception as e:  # noqa: BLE001
        return _error_text(e)


@mcp.tool()
async def events_am_tag(
    datum: str = "heute",
    stadt: str | None = None,
    kategorie: str | None = None,
    suchbegriff: str | None = None,
    nur_verfuegbar: bool = False,
    limit: int = 100,
) -> str:
    """Listet Ticketcorner-Events an einem Tag auf.

    Args:
        datum: 'heute', 'morgen', 'übermorgen', ein Wochentag (z.B. 'samstag'),
               'YYYY-MM-DD' oder 'DD.MM.YYYY'. Standard: heute.
        stadt: Optional, z.B. 'Zürich', 'Basel', 'Bern'.
        kategorie: Optional, z.B. 'Konzerte', 'Sport', 'Musical & Show', 'Comedy'.
        suchbegriff: Optional, Künstler oder Stichwort.
        nur_verfuegbar: Nur Events mit buchbaren Tickets.
        limit: Maximale Anzahl Events (Standard 100).
    """
    try:
        d = parse_day(datum)
        events, total = await fetch_events(d, d, stadt, kategorie, suchbegriff, nur_verfuegbar, limit)
    except Exception as e:  # noqa: BLE001
        return _error_text(e)
    if not events:
        return f"Keine Events gefunden für {d.isoformat()}" + (f" in {stadt}" if stadt else "") + "."
    lines = [_day_header(d, len(events))]
    if total and total > len(events):
        lines.append(f"(zeige {len(events)} von {total} Treffern)")
    lines += [_fmt_event(e) for e in events]
    return "\n".join(lines)


@mcp.tool()
async def events_zeitraum(
    von: str = "heute",
    tage: int = 7,
    stadt: str | None = None,
    kategorie: str | None = None,
    suchbegriff: str | None = None,
    nur_verfuegbar: bool = False,
    limit: int = 300,
) -> str:
    """Listet Ticketcorner-Events für mehrere Tage, gruppiert pro Tag.

    Args:
        von: Starttag (wie bei events_am_tag). Standard: heute.
        tage: Anzahl Tage ab Starttag (1–31). Standard: 7.
        stadt, kategorie, suchbegriff, nur_verfuegbar: wie bei events_am_tag.
        limit: Maximale Anzahl Events insgesamt.
    """
    try:
        start = parse_day(von)
        end = start + timedelta(days=max(1, min(int(tage), 31)) - 1)
        return await _range_report("Events", start, end, stadt, kategorie,
                                   suchbegriff, nur_verfuegbar, limit)
    except Exception as e:  # noqa: BLE001
        return _error_text(e)


if __name__ == "__main__":
    transport = os.getenv("MCP_TRANSPORT", "stdio")
    if transport == "stdio":
        mcp.run()
    else:
        # Cloud Run sets PORT. Stateless HTTP: no server-side session, so any
        # instance can answer any request (scales horizontally).
        mcp.run(
            transport="streamable-http",
            host=os.getenv("HOST", "0.0.0.0"),
            port=int(os.getenv("PORT", "8001")),
            stateless_http=True,
        )
