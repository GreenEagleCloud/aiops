"""
Eventfrog MCP server – Swiss events per day, for a date range or for the next weekend.

Data source: the official Eventfrog Public API v1 (https://docs.api.eventfrog.net/).
Needs an API key of type "Public API: Read" (Eventfrog → Settings → API keys),
passed as EVENTFROG_API_KEY.

Transports:
  stdio            python eventfrog_mcp.py                       (Claude Desktop / Claude Code)
  streamable-http  MCP_TRANSPORT=streamable-http python eventfrog_mcp.py
                   → http://<HOST>:<PORT>/mcp                      (Docker, Cloud Run, ADK agent)
"""

from __future__ import annotations

import asyncio
import json
import os
import time
import unicodedata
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

API_BASE = os.getenv("EVENTFROG_API_URL", "https://api.eventfrog.net/public/v1").rstrip("/")
API_KEY = os.getenv("EVENTFROG_API_KEY", "")
LANGUAGE = os.getenv("EVENTFROG_LANGUAGE", "de")
COUNTRY = os.getenv("EVENTFROG_COUNTRY", "CH")
DEFAULT_RADIUS_KM = float(os.getenv("EVENTFROG_RADIUS_KM", "10"))
TZ = ZoneInfo("Europe/Zurich")
PER_PAGE = 1000  # API maximum
MAX_PAGES = 3
CACHE_TTL_S = 10 * 60  # the API is rate-limited: cache identical queries for 10 minutes
RUBRIC_TTL_S = 24 * 60 * 60

# The events endpoint has no city filter, only lat/lng/radius or ZIP. Known cities
# are searched by radius; any other city name is matched against the venue's city.
CITY_COORDS: dict[str, tuple[float, float]] = {
    "zürich": (47.3769, 8.5417), "genf": (46.2044, 6.1432), "basel": (47.5596, 7.5886),
    "lausanne": (46.5197, 6.6323), "bern": (46.9480, 7.4474), "winterthur": (47.4988, 8.7237),
    "luzern": (47.0502, 8.3093), "st. gallen": (47.4245, 9.3767), "lugano": (46.0037, 8.9511),
    "biel": (47.1368, 7.2468), "thun": (46.7580, 7.6280), "fribourg": (46.8065, 7.1620),
    "schaffhausen": (47.6973, 8.6349), "chur": (46.8508, 9.5320), "neuchâtel": (46.9900, 6.9293),
    "sion": (46.2331, 7.3606), "aarau": (47.3925, 8.0444), "zug": (47.1662, 8.5155),
    "baden": (47.4733, 8.3059), "olten": (47.3498, 7.9033), "solothurn": (47.2088, 7.5323),
    "rapperswil": (47.2267, 8.8184), "frauenfeld": (47.5536, 8.8987), "uster": (47.3471, 8.7209),
    "davos": (46.8027, 9.8360), "interlaken": (46.6863, 7.8632), "montreux": (46.4312, 6.9107),
}
CITY_ALIASES = {
    "zurich": "zürich", "geneva": "genf", "genève": "genf", "geneve": "genf",
    "lucerne": "luzern", "berne": "bern", "st gallen": "st. gallen", "sankt gallen": "st. gallen",
    "biel/bienne": "biel", "bienne": "biel", "freiburg": "fribourg", "neuenburg": "neuchâtel",
    "neuchatel": "neuchâtel", "sitten": "sion",
}

mcp = FastMCP(
    "eventfrog",
    instructions=(
        "Lists public events in Switzerland from Eventfrog. Use events_wochenende for "
        "weekend questions, events_am_tag for a single day, events_zeitraum for several "
        "days and kategorien to see the available categories."
    ),
)


# ---------------------------------------------------------------- dates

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


# ---------------------------------------------------------------- API access

class EventfrogError(Exception):
    """An error with a message the agent can pass on to the user."""


_cache: dict[str, tuple[float, dict]] = {}


def _get_json(path: str, params: list[tuple[str, str]], ttl: float = CACHE_TTL_S) -> dict:
    if not API_KEY:
        raise EventfrogError(
            "Kein Eventfrog-API-Key konfiguriert (Umgebungsvariable EVENTFROG_API_KEY)."
        )
    url = f"{API_BASE}/{path}?{urllib.parse.urlencode(params)}"
    hit = _cache.get(url)
    if hit and time.monotonic() - hit[0] < ttl:
        return hit[1]
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {API_KEY}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise EventfrogError(
                f"Eventfrog lehnt den API-Key ab (HTTP {e.code}). Key und Typ "
                "'Public API: Read' prüfen."
            ) from e
        if e.code == 429:
            raise EventfrogError(
                "Eventfrog-Rate-Limit erreicht (HTTP 429). Bitte in einer Minute erneut versuchen."
            ) from e
        raise EventfrogError(f"Eventfrog-API-Fehler: HTTP {e.code}") from e
    except urllib.error.URLError as e:
        raise EventfrogError(f"Eventfrog-API nicht erreichbar: {e.reason}") from e
    _cache[url] = (time.monotonic(), data)
    return data


def _text(multilang: dict | None) -> str:
    """Pick the configured language from a multilingual field, else any language."""
    if not multilang:
        return ""
    for lang in (LANGUAGE, "de", "en", "fr", "it"):
        if multilang.get(lang):
            return multilang[lang]
    return next((v for v in multilang.values() if v), "")


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "").strip().lower()


def _rubrics() -> list[dict]:
    return _get_json("rubrics", [], ttl=RUBRIC_TTL_S).get("rubrics") or []


def _rubric_names() -> dict[int, str]:
    return {r["id"]: _text(r.get("title")) for r in _rubrics()}


def _rubric_ids(category: str) -> list[int]:
    """Rubric IDs whose title contains one of the comma-separated *category* terms,
    including their sub-rubrics."""
    rubs = _rubrics()
    ids: set[int] = set()
    for term in (_norm(c) for c in category.replace(";", ",").split(",")):
        if not term:
            continue
        found = {r["id"] for r in rubs
                 if any(term in _norm(t or "") for t in (r.get("title") or {}).values())}
        if not found:
            names = ", ".join(sorted({_text(r.get("title")) for r in rubs if not r.get("parentId")}))
            raise EventfrogError(f"Unbekannte Kategorie {term!r}. Verfügbar: {names}")
        ids |= found
    added = True
    while added:  # add children of matched rubrics
        new = {r["id"] for r in rubs if r.get("parentId") in ids} - ids
        ids |= new
        added = bool(new)
    return sorted(ids)


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(TZ)


def _locations(ids: list[str]) -> dict[str, dict]:
    """Fetch venues by ID, 100 per request (as recommended by the API docs)."""
    out: dict[str, dict] = {}
    unique = list(dict.fromkeys(ids))
    for i in range(0, len(unique), 100):
        params = [("id", x) for x in unique[i:i + 100]] + [("perPage", "100")]
        for loc in _get_json("locations", params).get("locations") or []:
            out[str(loc["id"])] = loc
    return out


def _fetch_events_sync(day_from: date, day_to: date, city: str | None, category: str | None,
                       search: str | None, only_available: bool,
                       radius_km: float | None) -> tuple[list[dict], int]:
    params: list[tuple[str, str]] = [
        ("from", day_from.isoformat()),
        ("to", day_to.isoformat()),
        ("country", COUNTRY),
        ("perPage", str(PER_PAGE)),
    ]
    city_key = CITY_ALIASES.get(_norm(city), _norm(city)) if city else None
    if city_key in CITY_COORDS:
        lat, lng = CITY_COORDS[city_key]
        params += [("lat", str(lat)), ("lng", str(lng)), ("r", str(radius_km or DEFAULT_RADIUS_KM))]
    if category:
        params += [("rubId", str(i)) for i in _rubric_ids(category)]
    if search:
        params.append(("q", search))

    raw: list[dict] = []
    api_total = 0
    for page in range(1, MAX_PAGES + 1):
        data = _get_json("events", params + [("page", str(page))])
        api_total = data.get("totalNumberOfResources") or api_total
        batch = data.get("events") or []
        raw += batch
        if len(raw) >= api_total or len(batch) < PER_PAGE:
            break
    not_fetched = max(0, api_total - len(raw))  # beyond MAX_PAGES pages

    raw = [e for e in raw if not e.get("cancelled") and e.get("visible", True)]
    if only_available:
        raw = [e for e in raw if not e.get("soldOut")]

    locs = _locations([lid for e in raw for lid in (e.get("locationIds") or [])[:1]])
    rubric_names = _rubric_names()
    events = []
    for e in raw:
        loc = locs.get(str((e.get("locationIds") or [None])[0]), {})
        ev = {
            "name": _text(e.get("title")),
            "start": _dt(e["begin"]),
            "end": _dt(e["end"]) if e.get("end") else None,
            "venue": _text(e.get("locationAlias")) or _text(loc.get("title")),
            "city": loc.get("city") or "",
            "category": rubric_names.get(e.get("rubricId"), ""),
            "sold_out": bool(e.get("soldOut")),
            "few_left": bool(e.get("littleTicketsLeft")),
            "price": e.get("lowestTicketPrice"),
            "link": e.get("url") or e.get("presaleLink"),
        }
        # Unknown city (no coordinates): match the venue's city instead.
        if city_key and city_key not in CITY_COORDS and _norm(ev["city"]) != city_key:
            continue
        events.append(ev)
    events.sort(key=lambda ev: ev["start"])
    # total = matching events (after local filters) + any the API had beyond our pages
    return events, len(events) + not_fetched


async def fetch_events(day_from: date, day_to: date, city=None, category=None, search=None,
                       only_available=False, radius_km=None) -> tuple[list[dict], int]:
    """All matching events in [day_from, day_to], sorted by start (incl. ongoing ones)."""
    return await asyncio.to_thread(_fetch_events_sync, day_from, day_to, city, category,
                                   search, only_available, radius_km)


# ---------------------------------------------------------------- formatting

WEEKDAY_DE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def _day_header(d: date, n: int) -> str:
    return f"## {WEEKDAY_DE[d.weekday()]}, {d.strftime('%d.%m.%Y')} — {n} Event(s)"


def _fmt_event(ev: dict) -> str:
    where = ", ".join(x for x in (ev["venue"], ev["city"]) if x)
    cat = f" [{ev['category']}]" if ev["category"] else ""
    flags = " (ausverkauft)" if ev["sold_out"] else " (nur noch wenige Tickets)" if ev["few_left"] else ""
    price = f", ab CHF {ev['price']:.0f}" if ev["price"] else ""
    until = ""
    if ev["end"] and ev["end"].date() > ev["start"].date():
        until = f" (bis {ev['end'].strftime('%d.%m.')})"
    more = f" (+{ev['more_places']} weitere Orte)" if ev.get("more_places") else ""
    line = f"- {ev['start'].strftime('%H:%M')}  {ev['name']}{cat}{until} — {where}{more}{price}{flags}"
    if ev["link"]:
        line += f"\n  {ev['link']}"
    return line


def _dedupe(evs: list[dict]) -> list[dict]:
    """Merge events with the same title on one day (e.g. one game offered in 5 towns)."""
    first: dict[str, dict] = {}
    for ev in evs:
        key = _norm(ev["name"])
        if key in first:
            first[key]["more_places"] = first[key].get("more_places", 0) + 1
        else:
            first[key] = ev
    return list(first.values())


def _spread(evs: list[dict], n: int) -> list[dict]:
    """Pick n events spread evenly over the (time-sorted) day instead of the first n."""
    if len(evs) <= n:
        return evs
    step = len(evs) / n
    return [evs[int(i * step)] for i in range(n)]


def _fmt_ongoing(ev: dict) -> str:
    where = ", ".join(x for x in (ev["venue"], ev["city"]) if x)
    until = f"bis {ev['end'].strftime('%d.%m.%Y')}" if ev["end"] else "laufend"
    cat = f" [{ev['category']}]" if ev["category"] else ""
    line = f"- {ev['name']}{cat} — {where} ({until})"
    return line + (f"\n  {ev['link']}" if ev["link"] else "")


async def _range_report(title: str, start: date, end: date, stadt, kategorie, suchbegriff,
                        nur_verfuegbar, umkreis_km, limit, mit_laufenden=False) -> str:
    events, total = await fetch_events(start, end, stadt, kategorie, suchbegriff,
                                       nur_verfuegbar, umkreis_km)
    # Events that began before the range (year-long courses, passes, exhibitions)
    # would otherwise flood the list: they are counted and listed separately.
    ongoing = [e for e in events if e["start"].date() < start]
    by_day: dict[date, list[dict]] = defaultdict(list)
    for ev in events:
        if ev["start"].date() >= start:
            by_day[ev["start"].date()].append(ev)
    for d, evs in by_day.items():
        by_day[d] = _dedupe(evs)
    days = (end - start).days + 1
    per_day = max(5, limit // days)  # spread the limit so one day cannot use it all

    out = [f"# {title} {start.strftime('%d.%m.')}–{end.strftime('%d.%m.%Y')}"
           + (f" in {stadt}" if stadt else "") + " (Quelle: Eventfrog)"]
    shown = sum(min(len(v), per_day) for v in by_day.values())
    if total - len(ongoing) > shown:
        out.append(f"(zeige {shown} von {total - len(ongoing)} Events – Filter verfeinern für mehr)")
    for i in range(days):
        d = start + timedelta(days=i)
        evs = by_day.get(d, [])
        out.append("")
        out.append(_day_header(d, len(evs)))
        out += [_fmt_event(e) for e in _spread(evs, per_day)] or ["- (keine)"]
        if len(evs) > per_day:
            out.append(f"- … und {len(evs) - per_day} weitere (Auswahl über den Tag verteilt; "
                       "mit kategorie/suchbegriff gezielter suchen)")
    if ongoing:
        out.append("")
        if mit_laufenden:
            out.append(f"## Laufend (bereits vorher begonnen) — {len(ongoing)}")
            out += [_fmt_ongoing(e) for e in ongoing[:per_day]]
        else:
            out.append(f"({len(ongoing)} laufende Angebote wie Kurse oder Ausstellungen, die schon "
                       "vorher begonnen haben, sind ausgeblendet – mit_laufenden=true zeigt sie.)")
    return "\n".join(out)


def _error_text(e: Exception) -> str:
    if isinstance(e, EventfrogError):
        return f"Fehler beim Abrufen: {e}"
    return f"Fehler beim Abrufen: {type(e).__name__}: {e}"


# ---------------------------------------------------------------- tools




@mcp.tool()
async def events_wochenende(
    stadt: str | None = None,
    kategorie: str | None = None,
    suchbegriff: str | None = None,
    nur_verfuegbar: bool = False,
    umkreis_km: float | None = None,
    mit_freitag: bool = True,
    wochen_spaeter: int = 0,
    limit: int = 200,
    mit_laufenden: bool = False,
) -> str:
    """Listet Events in der Schweiz für das nächste Wochenende (Fr–So), gruppiert pro Tag.

    Mo–Do: das kommende Wochenende. Fr–So: das laufende Wochenende ab heute.

    Args:
        stadt: Optional, z.B. 'Zürich', 'Basel', 'Bern'. Grosse Städte werden im Umkreis
               gesucht (umkreis_km), andere über den Ort des Veranstaltungsorts.
        kategorie: Optional, z.B. 'Konzert', 'Party', 'Theater', 'Sport', 'Kinder'
                   (siehe Tool kategorien). Mehrere mit Komma: 'Konzert, Theater'.
        suchbegriff: Optional, Künstler oder Stichwort (Volltextsuche).
        nur_verfuegbar: Ausverkaufte Events weglassen.
        umkreis_km: Suchradius um die Stadt in km (Standard 10).
        mit_laufenden: Auch Angebote zeigen, die schon vorher begonnen haben und noch
                       laufen (Kurse, Ausstellungen). Standard: nein.
        mit_freitag: Freitag zum Wochenende zählen (Standard: ja). Nein → nur Sa–So.
        wochen_spaeter: 0 = nächstes/laufendes Wochenende, 1 = das Wochenende danach, ...
        limit: Maximale Anzahl Events insgesamt.
    """
    try:
        start, end = weekend_range(max(0, int(wochen_spaeter)), mit_freitag)
        return await _range_report("Wochenende", start, end, stadt, kategorie, suchbegriff,
                                   nur_verfuegbar, umkreis_km, limit, mit_laufenden)
    except Exception as e:  # noqa: BLE001
        return _error_text(e)


@mcp.tool()
async def events_am_tag(
    datum: str = "heute",
    stadt: str | None = None,
    kategorie: str | None = None,
    suchbegriff: str | None = None,
    nur_verfuegbar: bool = False,
    umkreis_km: float | None = None,
    limit: int = 100,
    mit_laufenden: bool = False,
) -> str:
    """Listet Events in der Schweiz an einem Tag auf.

    Args:
        datum: 'heute', 'morgen', 'übermorgen', ein Wochentag (z.B. 'samstag'),
               'YYYY-MM-DD' oder 'DD.MM.YYYY'. Standard: heute.
        stadt: Optional, z.B. 'Zürich', 'Basel', 'Bern'. Grosse Städte werden im Umkreis
               gesucht (umkreis_km), andere über den Ort des Veranstaltungsorts.
        kategorie: Optional, z.B. 'Konzert', 'Party', 'Theater', 'Sport', 'Kinder'
                   (siehe Tool kategorien). Mehrere mit Komma: 'Konzert, Theater'.
        suchbegriff: Optional, Künstler oder Stichwort (Volltextsuche).
        nur_verfuegbar: Ausverkaufte Events weglassen.
        umkreis_km: Suchradius um die Stadt in km (Standard 10).
        mit_laufenden: Auch Angebote zeigen, die schon vorher begonnen haben und noch
                       laufen (Kurse, Ausstellungen). Standard: nein.
        limit: Maximale Anzahl Events.
    """
    try:
        d = parse_day(datum)
        return await _range_report("Events", d, d, stadt, kategorie, suchbegriff,
                                   nur_verfuegbar, umkreis_km, limit, mit_laufenden)
    except Exception as e:  # noqa: BLE001
        return _error_text(e)


@mcp.tool()
async def events_zeitraum(
    von: str = "heute",
    tage: int = 7,
    stadt: str | None = None,
    kategorie: str | None = None,
    suchbegriff: str | None = None,
    nur_verfuegbar: bool = False,
    umkreis_km: float | None = None,
    limit: int = 300,
    mit_laufenden: bool = False,
) -> str:
    """Listet Events in der Schweiz für mehrere Tage, gruppiert pro Tag.

    Args:
        von: Starttag (wie datum bei events_am_tag). Standard: heute.
        tage: Anzahl Tage ab Starttag (1–31). Standard: 7.
        stadt: Optional, z.B. 'Zürich', 'Basel', 'Bern'. Grosse Städte werden im Umkreis
               gesucht (umkreis_km), andere über den Ort des Veranstaltungsorts.
        kategorie: Optional, z.B. 'Konzert', 'Party', 'Theater', 'Sport', 'Kinder'
                   (siehe Tool kategorien). Mehrere mit Komma: 'Konzert, Theater'.
        suchbegriff: Optional, Künstler oder Stichwort (Volltextsuche).
        nur_verfuegbar: Ausverkaufte Events weglassen.
        umkreis_km: Suchradius um die Stadt in km (Standard 10).
        mit_laufenden: Auch Angebote zeigen, die schon vorher begonnen haben und noch
                       laufen (Kurse, Ausstellungen). Standard: nein.
        limit: Maximale Anzahl Events insgesamt.
    """
    try:
        start = parse_day(von)
        end = start + timedelta(days=max(1, min(int(tage), 31)) - 1)
        return await _range_report("Events", start, end, stadt, kategorie, suchbegriff,
                                   nur_verfuegbar, umkreis_km, limit, mit_laufenden)
    except Exception as e:  # noqa: BLE001
        return _error_text(e)


@mcp.tool()
async def kategorien() -> str:
    """Listet die Event-Kategorien von Eventfrog (Hauptkategorien mit Unterkategorien)."""
    try:
        rubs = await asyncio.to_thread(_rubrics)
    except Exception as e:  # noqa: BLE001
        return _error_text(e)
    children: dict[int, list[str]] = defaultdict(list)
    for r in rubs:
        if r.get("parentId"):
            children[r["parentId"]].append(_text(r.get("title")))
    lines = []
    for r in sorted((r for r in rubs if not r.get("parentId")), key=lambda r: _text(r.get("title"))):
        subs = ", ".join(sorted(children.get(r["id"], [])))
        lines.append(f"- {_text(r.get('title'))}" + (f": {subs}" if subs else ""))
    return "\n".join(lines) or "Keine Kategorien gefunden."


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
