"""Figures of the concept: the LLM supplies the data, this code draws.

Each figure type has a layout function that turns a ``Figure`` into a
``Drawing``: a list of simple shapes (rect, line, circle, text) in a 640-unit
wide coordinate system. Two backends draw the same list:

- ``to_svg``: inline SVG for the chat and the HTML document. Colours are design
  tokens (``var(--MAIN-TEXT-color)`` ...), so a figure follows the light/dark theme.
- ``draw_pdf``: the same shapes with fpdf2. Colours are the light theme's token
  values, read from ``app/ui/css/variables.css`` (no hex value in this code).

Layouts never raise on odd data: long texts wrap and are cut with "…", missing
numbers fall back to a schematic drawing that says so, surplus items are dropped.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field
from functools import cache
from html import escape
from pathlib import Path

from app.agent_repo.concept_team.schemas import Figure, FigureItem

W = 640          # width of the coordinate system
PAD = 16         # outer margin
INNER = W - 2 * PAD

# Colour roles → design tokens (app/ui/css/variables.css). Strokes that carry
# meaning use tokens with ≥ 3:1 contrast to the page in both themes; the brand
# green #38f75c is never a stroke or text colour in the light theme.
TOKENS: dict[str, str] = {
    "text": "--MAIN-TEXT-color",
    "muted": "--MENU-TEXT-color",
    "surface": "--MAIN-BG-color",
    "box": "--WIDGET-BG-color",
    "line": "--MENU-TEXT-color",
    "accent": "--MENU-SELECT-BAR-color",
    "accent_bg": "--NOTICE-TIP-BG",
    "accent_text": "--MENU-SELECT-TEXT-color",
    "bad": "--NOTICE-CAUTION-BORDER",
    "bad_bg": "--NOTICE-CAUTION-BG",
    "note": "--NOTICE-NOTE-BORDER",
    "note_bg": "--NOTICE-NOTE-BG",
}

# Box styles: (fill, stroke)
STYLES: dict[str, tuple[str, str]] = {
    "neutral": ("box", "line"),
    "accent": ("accent_bg", "accent"),
    "bad": ("bad_bg", "bad"),
    "note": ("note_bg", "note"),
}

VARIABLES_CSS = Path(__file__).resolve().parents[2] / "ui" / "css" / "variables.css"


# ── Display list ─────────────────────────────────────────────────────────────

@dataclass
class Rect:
    x: float
    y: float
    w: float
    h: float
    fill: str | None = "box"
    stroke: str | None = "line"
    r: float = 6
    sw: float = 1.5
    dash: bool = False


@dataclass
class Line:
    x1: float
    y1: float
    x2: float
    y2: float
    stroke: str = "line"
    sw: float = 1.5
    arrow: bool = False
    dash: bool = False


@dataclass
class Circle:
    cx: float
    cy: float
    r: float
    fill: str | None = "box"
    stroke: str | None = "line"
    sw: float = 1.5


@dataclass
class Text:
    x: float
    y: float          # baseline
    text: str
    size: float = 13
    weight: int = 400
    color: str = "text"
    anchor: str = "start"   # start | middle | end


@dataclass
class Drawing:
    height: float
    shapes: list = field(default_factory=list)
    title: str = ""
    desc: str = ""
    width: float = W


# ── Text helpers ─────────────────────────────────────────────────────────────

def char_width(size: float, weight: int = 400) -> float:
    """Average width of one character of IBM Plex Sans (conservative estimate)."""
    return size * (0.6 if weight >= 600 else 0.56)


def wrap(text: str, max_w: float, size: float, weight: int = 400, max_lines: int = 3) -> list[str]:
    """Greedy word wrap for SVG/PDF text (which does not wrap by itself); cut with '…'."""
    words = " ".join(str(text or "").split()).split(" ")
    if words == [""]:
        return []
    per = max(4, int(max_w / char_width(size, weight)))
    # Break compound words at their own hyphens first ("Mitarbeiter-" + "Anfrage").
    tokens = [(part, k == 0) for word in words for k, part in enumerate(re.split(r"(?<=-)(?=[^\W\d_])", word))]
    lines: list[str] = []
    cur = ""
    for part, space in tokens:
        while len(part) > per:                      # an overlong word is split
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(part[:per - 1] + "-")
            part = part[per - 1:]
        candidate = cur + (" " if space and cur else "") + part
        if len(candidate) <= per:
            cur = candidate
        else:
            lines.append(cur)
            cur = part
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:per - 1].rstrip(" ,;:-") + "…"
    return lines


def fmt_value(value: float | None, unit: str = "") -> str:
    if value is None:
        return ""
    if abs(value - round(value)) < 1e-9:
        text = f"{round(value):,}".replace(",", "'")
    else:
        text = f"{value:,.1f}".replace(",", "'")
    unit = unit.strip()
    if unit.lower() in ("anzahl", "count", "number", "stück"):   # a count has no unit
        unit = ""
    if not unit:
        return text
    return f"{text}{unit}" if unit == "%" else f"{text} {unit}"


class Canvas:
    def __init__(self) -> None:
        self.shapes: list = []

    def add(self, shape) -> None:
        self.shapes.append(shape)

    def lines(self, x: float, y: float, lines: list[str], size: float, weight: int = 400,
              color: str = "text", anchor: str = "start", lh: float | None = None) -> float:
        """Draw lines with the first baseline at y; returns the y below the block."""
        lh = lh or size * 1.32
        for i, line in enumerate(lines):
            self.add(Text(x, y + i * lh, line, size, weight, color, anchor))
        return y + len(lines) * lh

    def arrow(self, x1: float, y1: float, x2: float, y2: float, stroke: str = "line") -> None:
        self.add(Line(x1, y1, x2, y2, stroke, arrow=True))

    def drawing(self, height: float, figure: Figure | None = None) -> Drawing:
        return Drawing(height=math.ceil(height), shapes=self.shapes,
                       title=figure.title if figure else "", desc=figure.caption if figure else "")


# ── Cards: label + detail (+ value) in a box ─────────────────────────────────

LABEL = (13, 600, 17)    # size, weight, line height
DETAIL = (11.5, 400, 15)


@dataclass
class CardText:
    label: list[str]
    detail: list[str]
    value: str

    def height(self, pad: float = 10) -> float:
        h = pad * 2 + len(self.label) * LABEL[2]
        if self.detail:
            h += 3 + len(self.detail) * DETAIL[2]
        if self.value:
            h += 3 + DETAIL[2]
        return h


def card_text(item: FigureItem, w: float, label_lines: int = 2, detail_lines: int = 3,
              prefix: str = "", value: bool = True) -> CardText:
    inner = w - 20
    return CardText(wrap(prefix + item.label, inner, LABEL[0], LABEL[1], label_lines),
                    wrap(item.detail, inner, DETAIL[0], DETAIL[1], detail_lines),
                    fmt_value(item.value, item.unit) if value else "")


def draw_card(c: Canvas, x: float, y: float, w: float, h: float, ct: CardText, style: str = "neutral",
              dash: bool = False, sw: float = 1.5) -> None:
    fill, stroke = STYLES[style]
    c.add(Rect(x, y, w, h, fill, stroke, dash=dash, sw=sw))
    ty = c.lines(x + 10, y + 10 + LABEL[2] * 0.78, ct.label, *LABEL[:2], lh=LABEL[2])
    ty -= LABEL[2] * 0.78
    if ct.detail:
        ty = c.lines(x + 10, ty + 3 + DETAIL[2] * 0.8, ct.detail, *DETAIL[:2], color="muted", lh=DETAIL[2])
        ty -= DETAIL[2] * 0.8
    if ct.value:
        c.add(Text(x + 10, ty + 3 + DETAIL[2] * 0.8, ct.value, 12, 600, "accent_text" if style == "accent" else "text"))


def _style(item: FigureItem | None, default: str = "neutral") -> str:
    return "accent" if item is not None and item.accent else default


def _empty(figure: Figure, message: str = "Keine Daten für diese Abbildung.") -> Drawing:
    c = Canvas()
    c.add(Rect(PAD, PAD, INNER, 48, "box", "line", dash=True))
    c.add(Text(W / 2, PAD + 29, message, 12.5, 400, "muted", "middle"))
    return c.drawing(PAD * 2 + 48, figure)


def _note(c: Canvas, y: float, text: str) -> float:
    for line in wrap(text, INNER, 11.5, 400, 2):
        c.add(Text(PAD, y + 12, line, 11.5, 400, "muted"))
        y += 15
    return y


# ── Layouts ──────────────────────────────────────────────────────────────────

def _legend_head(c: Canvas, x: float, y: float, text: str, style: str) -> None:
    fill, stroke = STYLES[style]
    c.add(Rect(x, y - 10, 11, 11, fill, stroke, r=2, sw=1.5))
    c.add(Text(x + 17, y, text, 12, 600, "muted"))


def beforeafter(f: Figure) -> Drawing:
    """Warum: today (without the solution) next to the target state, aspect by aspect."""
    items = [i for i in f.items if i.label or i.before or i.after][:6]
    if not items:
        return _empty(f)
    c = Canvas()
    lx, lw = PAD, 128
    bx, bw = 156, 208
    ax1, ax2 = bx + bw + 6, 402
    rx, rw = 410, W - PAD - 410
    _legend_head(c, bx, PAD + 12, f.left_label or "Heute", "bad")
    _legend_head(c, rx, PAD + 12, f.right_label or "Mit dem Konzept", "accent")
    y = PAD + 26
    for item in items:
        label = wrap(item.label, lw, LABEL[0], LABEL[1], 3)
        before = wrap(item.before or "–", bw - 20, 12.5, 400, 4)
        after = wrap(item.after or item.detail or "–", rw - 20, 12.5, 400, 4)
        h = max(40, 20 + max(len(label) * LABEL[2], len(before) * 16, len(after) * 16))
        mid = y + h / 2
        c.lines(lx, mid - len(label) * LABEL[2] / 2 + LABEL[2] * 0.75, label, *LABEL[:2], lh=LABEL[2])
        c.add(Rect(bx, y, bw, h, *STYLES["bad"]))
        c.lines(bx + 10, mid - len(before) * 8 + 12, before, 12.5, lh=16)
        c.arrow(ax1, mid, ax2, mid)
        c.add(Rect(rx, y, rw, h, *STYLES["accent"], sw=2 if item.accent else 1.5))
        c.lines(rx + 10, mid - len(after) * 8 + 12, after, 12.5, lh=16)
        y += h + 10
    return c.drawing(y - 10 + PAD, f)


def _numeric(items: list[FigureItem]) -> bool:
    """True if all items have a positive number with one shared unit (one axis)."""
    return (len(items) > 0 and all(i.value is not None and i.value >= 0 for i in items)
            and max(i.value for i in items) > 0 and len({i.unit.strip() for i in items}) == 1)


def bars(f: Figure, sort: bool, default: str, recommend: bool) -> Drawing:
    """Horizontal bars on one shared axis (pressure, compare); cards without numbers."""
    items = [i for i in f.items if i.label][:7]
    if not items:
        return _empty(f)
    if not _numeric(items):
        return cards(f, items, "bad" if default == "bad" else "neutral",
                     note="Schematisch: keine Zahlen mit gemeinsamer Einheit, daher ohne Balken.")
    if sort:
        items = sorted(items, key=lambda i: -(i.value or 0))
    c = Canvas()
    lw, x0 = 196, 228
    reserve = 120 + (75 if recommend and any(i.accent for i in items) else 0)  # value + 'empfohlen'
    max_bar = W - PAD - x0 - reserve
    top = max(i.value or 0 for i in items)
    y = PAD
    rows = []
    for item in items:
        ct = CardText(wrap(item.label, lw, LABEL[0], LABEL[1], 2), wrap(item.detail, lw, *DETAIL[:2], 2), "")
        h = max(34, len(ct.label) * LABEL[2] + (len(ct.detail) * DETAIL[2] + 2 if ct.detail else 0) + 8)
        rows.append((item, ct, y, h))
        y += h + 8
    c.add(Line(x0, PAD - 4, x0, y - 4, "line", sw=1))           # shared baseline
    for item, ct, ry, h in rows:
        ty = c.lines(PAD, ry + 4 + LABEL[2] * 0.75, ct.label, *LABEL[:2], lh=LABEL[2])
        if ct.detail:
            c.lines(PAD, ty - LABEL[2] * 0.75 + 2 + DETAIL[2] * 0.8, ct.detail, *DETAIL[:2], color="muted",
                    lh=DETAIL[2])
        bw = max(3, (item.value or 0) / top * max_bar)
        mid = ry + h / 2
        role = "accent" if item.accent else default
        c.add(Rect(x0, mid - 10, bw, 20, role, None, r=4))
        value = fmt_value(item.value, item.unit)
        c.add(Text(x0 + bw + 8, mid + 4.5, value, 12.5, 600, "text"))
        if recommend and item.accent:
            c.add(Text(x0 + bw + 8 + len(value) * char_width(12.5, 600) + 6, mid + 4.5, "empfohlen",
                       11.5, 600, "accent_text"))
    y -= 8
    return c.drawing(y + PAD, f)


def cards(f: Figure, items: list[FigureItem], default: str = "neutral", note: str = "") -> Drawing:
    """Cards in a grid; the fallback for figures without (comparable) numbers."""
    items = items[:6]
    if not items:
        return _empty(f)
    n = len(items)
    cols = 2 if n in (2, 4) else min(3, n)
    gap = 12
    w = (INNER - (cols - 1) * gap) / cols
    c = Canvas()
    y = PAD
    for start in range(0, n, cols):
        row = items[start:start + cols]
        texts = [card_text(i, w, 2, 4) for i in row]
        h = max(t.height() for t in texts)
        for j, (item, ct) in enumerate(zip(row, texts)):
            draw_card(c, PAD + j * (w + gap), y, w, h, ct, _style(item, default), sw=2 if item.accent else 1.5)
        y += h + gap
    y -= gap
    if note:
        y = _note(c, y + 6, note)
    return c.drawing(y + PAD, f)


def blackbox(f: Figure) -> Drawing:
    """Was: inputs → the solution as a box (internals hidden) → results."""
    def group(i: FigureItem) -> str:
        g = i.group.strip().lower()
        return "in" if g in ("in", "input", "inputs", "eingabe") else (
            "out" if g in ("out", "output", "outputs", "ausgabe", "ergebnis") else "core")

    items = [i for i in f.items if i.label]
    ins = [i for i in items if group(i) == "in"][:5]
    outs = [i for i in items if group(i) == "out"][:5]
    core = [i for i in items if group(i) == "core"][:4]
    if not items and not f.center:
        return _empty(f)
    c = Canvas()
    sw_, cx, cw = 168, 228, 184
    ox = W - PAD - sw_
    top = PAD + 22
    if ins:
        c.add(Text(PAD, PAD + 10, "Eingaben", 11.5, 600, "muted"))
    if outs:
        c.add(Text(ox, PAD + 10, "Ergebnisse", 11.5, 600, "muted"))

    def column(col: list[FigureItem]) -> list[tuple[FigureItem, CardText, float]]:
        texts = [card_text(i, sw_, 2, 2, value=False) for i in col]
        return [(i, t, t.height(8)) for i, t in zip(col, texts)]

    cin, cout = column(ins), column(outs)
    name = wrap(f.center or "Lösung", cw - 20, 14.5, 600, 3)
    core_lines = [wrap("· " + i.label, cw - 20, 12, 400, 2) for i in core]
    hc = 24 + len(name) * 19 + (8 + sum(len(lines) * 15 for lines in core_lines) if core else 0)
    h_in = sum(h for *_, h in cin) + 12 * max(0, len(cin) - 1)
    h_out = sum(h for *_, h in cout) + 12 * max(0, len(cout) - 1)
    height = max(h_in, h_out, hc, 80)

    c.add(Rect(cx, top, cw, height, "accent_bg", "accent", r=10, sw=2.5))
    ty = top + (height - hc) / 2 + 12 + 19 * 0.75
    ty = c.lines(cx + cw / 2, ty, name, 14.5, 600, "text", "middle", lh=19)
    if core:
        ty += 8 - 19 * 0.75 + 15 * 0.8
        for lines in core_lines:
            ty = c.lines(cx + 12, ty, lines, 12, 400, "muted", lh=15)

    def side(col, x: float, to_center: bool) -> None:
        h_col = sum(h for *_, h in col) + 12 * max(0, len(col) - 1)
        y = top + (height - h_col) / 2
        for item, ct, h in col:
            fill, stroke = STYLES["accent" if item.accent else "neutral"]
            c.add(Rect(x, y, sw_, h, fill, stroke))
            ly = c.lines(x + 10, y + 8 + LABEL[2] * 0.78, ct.label, *LABEL[:2], lh=LABEL[2]) - LABEL[2] * 0.78
            if ct.detail:
                c.lines(x + 10, ly + 3 + DETAIL[2] * 0.8, ct.detail, *DETAIL[:2], color="muted", lh=DETAIL[2])
            mid = y + h / 2
            if to_center:
                c.arrow(x + sw_ + 2, mid, cx - 3, mid)
            else:
                c.arrow(cx + cw + 3, mid, x - 3, mid)
            y += h + 12

    side(cin, PAD, True)
    side(cout, ox, False)
    return c.drawing(top + height + PAD, f)


def flow(f: Figure) -> Drawing:
    """Wie: steps in reading order, wrapped into rows of at most four."""
    items = [i for i in f.items if i.label][:8]
    if not items:
        return _empty(f)
    n = len(items)
    cols = n if n <= 4 else (3 if n in (5, 6) else 4)
    gap, row_gap = 34, 36
    w = (INNER - (cols - 1) * gap) / cols
    c = Canvas()
    y = PAD
    prev: tuple[float, float] | None = None           # bottom centre of the previous row's last box
    for start in range(0, n, cols):
        row = items[start:start + cols]
        texts = [card_text(i, w, 3, 4, prefix=f"{start + j + 1}. ") for j, i in enumerate(row)]
        h = max(t.height() for t in texts)
        if prev is not None:                           # connector from the previous row
            px, py = prev
            fx = PAD + w / 2
            mid = py + row_gap / 2
            c.add(Line(px, py + 2, px, mid))
            c.add(Line(px, mid, fx, mid))
            c.arrow(fx, mid, fx, y - 3)
        for j, (item, ct) in enumerate(zip(row, texts)):
            x = PAD + j * (w + gap)
            draw_card(c, x, y, w, h, ct, _style(item), sw=2 if item.accent else 1.5)
            if j < len(row) - 1:
                c.arrow(x + w + 3, y + h / 2, x + w + gap - 3, y + h / 2)
        last_x = PAD + (len(row) - 1) * (w + gap)
        prev = (last_x + w / 2, y + h)
        y += h + row_gap
    return c.drawing(y - row_gap + PAD, f)


def _exit(dx: float, dy: float, hw: float, hh: float) -> float:
    """Distance factor at which a ray from a box centre leaves the box."""
    tx = hw / abs(dx) if dx else math.inf
    ty = hh / abs(dy) if dy else math.inf
    return min(tx, ty)


def cycle(f: Figure) -> Drawing:
    """Wie: a loop of steps around what it keeps going."""
    items = [i for i in f.items if i.label][:6]
    if len(items) < 2:
        return flow(f)
    n = len(items)
    bw = 156
    texts = [card_text(i, bw, 2, 2, value=False) for i in items]
    bh = max(t.height(8) for t in texts)
    cx, rx = W / 2, W / 2 - PAD - bw / 2 - 4
    ry = max(92, bh + 34)
    cy = PAD + bh / 2 + ry
    c = Canvas()
    centres = []
    for k in range(n):
        a = math.radians(-90 + 360 * k / n)
        centres.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    for k in range(n):                                  # arrows first, boxes on top
        (x1, y1), (x2, y2) = centres[k], centres[(k + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        dist = math.hypot(dx, dy) or 1
        ux, uy = dx / dist, dy / dist
        off = 10 if n == 2 else 0                       # two arrows between the same boxes
        ox, oy = -uy * off, ux * off
        t1 = _exit(dx, dy, bw / 2, bh / 2) * dist + 4
        t2 = _exit(dx, dy, bw / 2, bh / 2) * dist + 5
        if dist - t1 - t2 > 6:
            c.arrow(x1 + ox + ux * t1, y1 + oy + uy * t1, x2 + ox - ux * t2, y2 + oy - uy * t2)
    for (x, y), item, ct in zip(centres, items, texts):
        bx, by = x - bw / 2, y - bh / 2
        fill, stroke = STYLES[_style(item)]
        c.add(Rect(bx, by, bw, bh, fill, stroke, sw=2 if item.accent else 1.5))
        ly = c.lines(bx + 10, by + 8 + LABEL[2] * 0.78, ct.label, *LABEL[:2], lh=LABEL[2]) - LABEL[2] * 0.78
        if ct.detail:
            c.lines(bx + 10, ly + 3 + DETAIL[2] * 0.8, ct.detail, *DETAIL[:2], color="muted", lh=DETAIL[2])
    if f.center:
        lines = wrap(f.center, 170, 13, 600, 3)
        c.lines(cx, cy - len(lines) * 8.5 + 12, lines, 13, 600, "muted", "middle", lh=17)
    return c.drawing(max(y for _, y in centres) + bh / 2 + PAD, f)


def timeline(f: Figure) -> Drawing:
    """Wie: phases on a time axis; widths follow the durations if the dossier gives them."""
    items = [i for i in f.items if i.label][:7]
    if not items:
        return _empty(f)
    n = len(items)
    gap, min_w = 3, 76
    avail = INNER - gap * (n - 1)
    proportional = all(i.value is not None and i.value > 0 for i in items) and len({i.unit for i in items}) == 1
    if proportional:
        total = sum(i.value for i in items)
        widths = [min_w + (avail - min_w * n) * i.value / total for i in items]
    else:
        widths = [avail / n] * n
    c = Canvas()
    band_y, band_h = PAD, 28
    axis_y = band_y + band_h + 10
    c.arrow(PAD, axis_y, W - PAD, axis_y)
    x = PAD
    bottom = axis_y
    for item, w in zip(items, widths):
        style = "accent" if item.accent else "note"
        fill, stroke = STYLES[style]
        c.add(Rect(x, band_y, w, band_h, fill, stroke, r=4))
        value = fmt_value(item.value, item.unit)
        if value and len(value) * char_width(11.5, 600) < w - 10:
            c.add(Text(x + w / 2, band_y + 18.5, value, 11.5, 600, "text", "middle"))
        c.add(Line(x + 1, axis_y - 4, x + 1, axis_y + 4, "line", sw=1.5))
        label = wrap(item.label, w - 6, 12.5, 600, 3)
        ty = c.lines(x + 1, axis_y + 22, label, 12.5, 600, lh=16)
        detail = wrap(item.detail, w - 6, 11.5, 400, 4)
        ty = c.lines(x + 1, ty - 16 + 4 + 15 * 0.8 + 2, detail, 11.5, 400, "muted", lh=15) if detail else ty
        bottom = max(bottom, ty)
        x += w + gap
    y = bottom
    if not proportional:
        y = _note(c, y + 2, "Gleich breite Phasen: Das Dossier nennt keine vergleichbaren Dauern.")
    return c.drawing(y + PAD - 6, f)


def stack(f: Figure) -> Drawing:
    """Wie: layers of the solution, top to bottom."""
    items = [i for i in f.items if i.label][:7]
    if not items:
        return _empty(f)
    c = Canvas()
    lw, dx = 190, PAD + 214
    dw = W - PAD - dx - 10
    y = PAD
    for item in items:
        label = wrap(item.label, lw, LABEL[0], LABEL[1], 2)
        detail = wrap(item.detail, dw, 12, 400, 3)
        h = max(40, 18 + max(len(label) * LABEL[2], len(detail) * 15.5))
        fill, stroke = STYLES[_style(item)]
        c.add(Rect(PAD, y, INNER, h, fill, stroke, sw=2 if item.accent else 1.5))
        mid = y + h / 2
        c.lines(PAD + 12, mid - len(label) * LABEL[2] / 2 + LABEL[2] * 0.75, label, *LABEL[:2], lh=LABEL[2])
        if detail:
            c.lines(dx, mid - len(detail) * 15.5 / 2 + 15.5 * 0.75, detail, 12, 400, "muted", lh=15.5)
        y += h + 6
    return c.drawing(y - 6 + PAD, f)


def matrix(f: Figure) -> Drawing:
    """Grenzen: a 2x2 trade-off. Items: top left, top right, bottom left, bottom right."""
    items: list[FigureItem | None] = [i for i in f.items if i.label][:4]
    if not items:
        return _empty(f)
    items += [None] * (4 - len(items))
    c = Canvas()
    gx, gap = PAD + 34, 8
    cw = (W - PAD - gx - gap) / 2
    gy = PAD + 22
    texts = [card_text(i, cw, 2, 4) if i else None for i in items]
    heights = [max(84, *(t.height() for t in pair if t)) if any(pair) else 84
               for pair in (texts[:2], texts[2:])]
    if f.y_label:
        c.add(Text(PAD, PAD + 10, f.y_label, 12, 600, "muted"))
    y = gy
    for r in range(2):
        for col in range(2):
            k = r * 2 + col
            x = gx + col * (cw + gap)
            item, ct = items[k], texts[k]
            if item is None or ct is None:
                c.add(Rect(x, y, cw, heights[r], None, "line", dash=True))
                c.add(Text(x + cw / 2, y + heights[r] / 2 + 4, "–", 13, 400, "muted", "middle"))
            else:
                draw_card(c, x, y, cw, heights[r], ct, _style(item), sw=2.5 if item.accent else 1.5)
        y += heights[r] + gap
    bottom = y - gap
    c.arrow(PAD + 14, bottom, PAD + 14, gy - 2)                 # y axis: low → high
    c.arrow(gx, bottom + 12, W - PAD, bottom + 12)              # x axis: low → high
    if f.x_label:
        c.add(Text(W - PAD, bottom + 30, f.x_label, 12, 600, "muted", "end"))
    c.add(Text(gx, bottom + 30, "niedrig", 11, 400, "muted"))
    return c.drawing(bottom + 30 + PAD - 4, f)


def render(figure: Figure) -> Drawing:
    """Layout of one figure (never raises: unexpected data gives a schematic drawing)."""
    layouts = {
        "beforeafter": beforeafter,
        "pressure": lambda f: bars(f, sort=True, default="bad", recommend=False),
        "blackbox": blackbox,
        "flow": flow,
        "cycle": cycle,
        "timeline": timeline,
        "stack": stack,
        "matrix": matrix,
        "compare": lambda f: bars(f, sort=False, default="note", recommend=True),
    }
    try:
        return layouts.get(figure.type, flow)(figure)
    except Exception:  # noqa: BLE001 - a figure must never break the document
        return cards(figure, [i for i in figure.items if i.label])


def spine(levels: list[tuple[str, list[str]]]) -> Drawing:
    """The ladder Warum → Was → Wie → Grenzen with the section titles of each level."""
    c = Canvas()
    n = max(1, len(levels))
    gap = 28
    w = (INNER - (n - 1) * gap) / n
    bottom = PAD + 34
    for k, (label, titles) in enumerate(levels):
        x = PAD + k * (w + gap)
        c.add(Rect(x, PAD, w, 34, "note_bg", "note"))
        c.add(Text(x + w / 2, PAD + 22, label, 13.5, 600, "text", "middle"))
        if k < n - 1:
            c.arrow(x + w + 3, PAD + 17, x + w + gap - 3, PAD + 17)
        y = PAD + 34 + 18
        for title in titles[:4]:
            lines = wrap(title, w - 4, 11.5, 400, 3)
            y = c.lines(x + 2, y, lines, 11.5, 400, "muted", lh=15) + 6
        bottom = max(bottom, y - 6 - 15 + 4)
    return Drawing(height=math.ceil(bottom + PAD), shapes=c.shapes,
                   title="Aufbau des Konzepts", desc="Die Leiter Warum, Was, Wie, Grenzen mit ihren Abschnitten.")


# ── SVG backend ──────────────────────────────────────────────────────────────

def _var(role: str | None) -> str:
    return "none" if role is None else f"var({TOKENS[role]})"


def _n(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def to_svg(d: Drawing, uid: str = "") -> str:
    """Inline SVG on ONE line (a blank line would end a Markdown HTML block)."""
    uid = uid or "f" + hashlib.sha1(repr((d.title, d.desc, d.shapes)).encode()).hexdigest()[:10]
    markers = sorted({s.stroke for s in d.shapes if isinstance(s, Line) and s.arrow})
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_n(d.width)} {_n(d.height)}" '
           f'role="img" aria-labelledby="{uid}-t {uid}-d" class="concept-figure" '
           f'style="width:100%;height:auto;min-width:600px;font-family:inherit">',
           f'<title id="{uid}-t">{escape(d.title)}</title><desc id="{uid}-d">{escape(d.desc)}</desc>']
    if markers:
        out.append("<defs>" + "".join(
            f'<marker id="{uid}-m-{m}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" '
            f'style="fill:{_var(m)}"/></marker>' for m in markers) + "</defs>")
    for s in d.shapes:
        if isinstance(s, Rect):
            dash = ";stroke-dasharray:5 4" if s.dash else ""
            out.append(f'<rect x="{_n(s.x)}" y="{_n(s.y)}" width="{_n(s.w)}" height="{_n(s.h)}" '
                       f'rx="{_n(s.r)}" style="fill:{_var(s.fill)};stroke:{_var(s.stroke)};'
                       f'stroke-width:{_n(s.sw)}{dash}"/>')
        elif isinstance(s, Line):
            dash = ";stroke-dasharray:5 4" if s.dash else ""
            end = f' marker-end="url(#{uid}-m-{s.stroke})"' if s.arrow else ""
            out.append(f'<line x1="{_n(s.x1)}" y1="{_n(s.y1)}" x2="{_n(s.x2)}" y2="{_n(s.y2)}" '
                       f'style="stroke:{_var(s.stroke)};stroke-width:{_n(s.sw)}{dash}"{end}/>')
        elif isinstance(s, Circle):
            out.append(f'<circle cx="{_n(s.cx)}" cy="{_n(s.cy)}" r="{_n(s.r)}" '
                       f'style="fill:{_var(s.fill)};stroke:{_var(s.stroke)};stroke-width:{_n(s.sw)}"/>')
        elif isinstance(s, Text):
            out.append(f'<text x="{_n(s.x)}" y="{_n(s.y)}" text-anchor="{s.anchor}" '
                       f'style="fill:{_var(s.color)};font-size:{_n(s.size)}px;font-weight:{s.weight}">'
                       f'{escape(s.text)}</text>')
    out.append("</svg>")
    return "".join(out)


# ── PDF backend ──────────────────────────────────────────────────────────────

@cache
def light_colors(css_path: Path = VARIABLES_CSS) -> dict[str, tuple[int, int, int]]:
    """RGB of every colour role in the light theme, resolved from variables.css."""
    css = re.sub(r"/\*.*?\*/", "", css_path.read_text(encoding="utf-8"), flags=re.S)
    values: dict[str, str] = {}
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if "dark" in selector:
            continue
        for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", body):
            values[name] = value.strip()

    def resolve(value: str, depth: int = 0) -> str:
        m = re.fullmatch(r"var\((--[\w-]+)\)", value.strip())
        return resolve(values.get(m.group(1), ""), depth + 1) if m and depth < 10 else value.strip()

    colors: dict[str, tuple[int, int, int]] = {}
    for role, token in TOKENS.items():
        hexv = resolve(values.get(token, "")).lstrip("#")
        if len(hexv) == 3:
            hexv = "".join(ch * 2 for ch in hexv)
        colors[role] = tuple(int(hexv[i:i + 2], 16) for i in (0, 2, 4)) if re.fullmatch(r"[0-9a-fA-F]{6}", hexv) \
            else (0, 0, 0)
    return colors


def draw_pdf(pdf, d: Drawing, x0: float, y0: float, width_mm: float, font: str,
             clean=lambda t: t) -> float:
    """Draw a Drawing at (x0, y0) mm, ``width_mm`` wide; returns its height in mm."""
    s = width_mm / d.width
    col = light_colors()

    def fill(role):
        if role:
            pdf.set_fill_color(*col[role])
        return role is not None

    def stroke(role, sw):
        if role:
            pdf.set_draw_color(*col[role])
            pdf.set_line_width(sw * s)
        return role is not None

    for sh in d.shapes:
        if isinstance(sh, Rect):
            f, st = fill(sh.fill), stroke(sh.stroke, sh.sw)
            if not (f or st):
                continue
            if sh.dash:
                pdf.set_dash_pattern(dash=1.4, gap=1.1)
            pdf.rect(x0 + sh.x * s, y0 + sh.y * s, sh.w * s, sh.h * s, style=("F" if f else "") + ("D" if st else ""),
                     round_corners=sh.r > 0, corner_radius=sh.r * s)
            if sh.dash:
                pdf.set_dash_pattern()
        elif isinstance(sh, Line):
            stroke(sh.stroke, sh.sw)
            x1, y1, x2, y2 = (x0 + sh.x1 * s, y0 + sh.y1 * s, x0 + sh.x2 * s, y0 + sh.y2 * s)
            if sh.arrow:
                length = math.hypot(x2 - x1, y2 - y1) or 1
                ux, uy = (x2 - x1) / length, (y2 - y1) / length
                head = 7 * s
                bx, by = x2 - ux * head, y2 - uy * head
                pdf.line(x1, y1, bx + ux * 0.3, by + uy * 0.3)
                pdf.set_fill_color(*col[sh.stroke])
                pdf.polygon([(x2, y2), (bx - uy * head * 0.5, by + ux * head * 0.5),
                             (bx + uy * head * 0.5, by - ux * head * 0.5)], style="F")
            else:
                if sh.dash:
                    pdf.set_dash_pattern(dash=1.4, gap=1.1)
                pdf.line(x1, y1, x2, y2)
                if sh.dash:
                    pdf.set_dash_pattern()
        elif isinstance(sh, Circle):
            f, st = fill(sh.fill), stroke(sh.stroke, sh.sw)
            r = sh.r * s
            pdf.ellipse(x0 + sh.cx * s - r, y0 + sh.cy * s - r, 2 * r, 2 * r,
                        style=("F" if f else "") + ("D" if st else "") or "D")
        elif isinstance(sh, Text):
            text = clean(sh.text)
            if not text:
                continue
            pdf.set_font(font, "B" if sh.weight >= 600 else "", sh.size * s / 0.3528)
            pdf.set_text_color(*col[sh.color])
            width = pdf.get_string_width(text)
            x = x0 + sh.x * s - (width / 2 if sh.anchor == "middle" else width if sh.anchor == "end" else 0)
            pdf.text(x, y0 + sh.y * s, text)
    pdf.set_text_color(0, 0, 0)
    pdf.set_draw_color(0, 0, 0)
    pdf.set_line_width(0.2)
    return d.height * s
