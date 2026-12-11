"""The concept as Markdown, HTML and PDF, built from the structured ``Concept``.

Every format follows the same ladder Warum → Was → Wie → Grenzen. Each section
opens with its level, title and lead (why it matters), then its figure, then
the details. A map (Landkarte) lists all leads before any detail.

- Markdown, three variants of the figures: ``text`` (a described figure, for the
  .md file and the challenger), ``svg`` (inline SVG, for the chat) and
  ``placeholder`` (``[[figure:key]]`` lines that the PDF renderer draws).
- HTML: one self-contained file in the greenEagle.cloud corporate design
  (design tokens from app/ui/css/variables.css, IBM Plex Sans embedded,
  light/dark theme, left navigation by level).
- PDF: the placeholder Markdown rendered by ``markdown_to_pdf`` with the figures
  drawn as vector graphics.
"""

from __future__ import annotations

import base64
import re
from datetime import datetime
from functools import cache
from html import escape
from pathlib import Path
from typing import Literal

from app.agent_repo.concept_team import figures
from app.agent_repo.concept_team.ladder import KIND_LABEL, KIND_ORDER
from app.agent_repo.concept_team.schemas import Challenge, Concept, Figure, Finding, Section
from app.context.artifacts.artifact_tools import clean_pdf_text, markdown_to_pdf

FigureMode = Literal["text", "svg", "placeholder"]

UI_DIR = Path(__file__).resolve().parents[2] / "ui"
SEVERITY_LABEL = {"blocker": "BLOCKER", "major": "MAJOR", "minor": "minor"}
CREDIT = "Erstellt vom Concept Team (Researcher → Konzept-Architekt ⇄ Challenger)."


def level_label(section: Section) -> str:
    return KIND_LABEL.get(section.kind, section.kind)


def numbered(concept: Concept) -> list[tuple[int, Section]]:
    """Figure numbers in document order."""
    return list(enumerate(concept.sections, 1))


def _serves_title(concept: Concept, section: Section) -> str:
    target = next((s for s in concept.sections if s.id == section.serves), None)
    return target.title if target else ""


# ── Figures as text ──────────────────────────────────────────────────────────

_MATRIX_POS = ("oben links", "oben rechts", "unten links", "unten rechts")
_BLACKBOX_GROUP = {"in": "Eingabe", "out": "Ergebnis"}


def figure_items_text(f: Figure) -> list[str]:
    """The figure's data as bullet points (Markdown file, challenger, screen readers)."""
    lines = []
    items = [i for i in f.items if i.label]
    for k, i in enumerate(items):
        value = figures.fmt_value(i.value, i.unit)
        mark = " (empfohlen)" if i.accent and f.type == "compare" else " (Schwerpunkt)" if i.accent else ""
        if f.type == "beforeafter":
            text = f"{i.label}: {i.before or '–'} → {i.after or i.detail or '–'}"
        elif f.type == "matrix":
            text = f"{_MATRIX_POS[k] if k < 4 else ''}: {i.label}" + (f" – {i.detail}" if i.detail else "")
        elif f.type == "blackbox":
            group = _BLACKBOX_GROUP.get(i.group.strip().lower(), "Kern")
            text = f"{group}: {i.label}" + (f" – {i.detail}" if i.detail else "")
        else:
            text = i.label + (f" – {i.detail}" if i.detail else "")
        lines.append(text + (f" ({value})" if value and f.type != "beforeafter" else "") + mark)
    if f.type == "matrix" and (f.x_label or f.y_label):
        lines.append(f"Achsen: horizontal {f.x_label or '–'}, vertikal {f.y_label or '–'}")
    if f.type == "blackbox" and f.center:
        lines.insert(0, f"Lösung: {f.center}")
    if f.type == "beforeafter" and (f.left_label or f.right_label):
        lines.insert(0, f"{f.left_label or 'Heute'} → {f.right_label or 'Mit dem Konzept'}")
    return lines


def figure_markdown(f: Figure, number: int, mode: FigureMode, key: str) -> str:
    head = f"**Abbildung {number}: {f.title}**"
    if mode == "svg":
        svg = figures.to_svg(figures.render(f))  # id from the content: v1 and v2 share a chat page
        return (f'<div class="concept-figure-wrap" style="overflow-x:auto">{svg}</div>\n\n'
                f"{head}  \n*{f.caption}*")
    if mode == "placeholder":
        return f"[[figure:{key}]]\n\n**Abbildung {number}: {f.title}.** {f.caption}"
    items = "\n".join(f"> - {line}" for line in figure_items_text(f))
    return f"> {head}  \n> *{f.caption}*\n>\n{items}"


# ── Markdown ─────────────────────────────────────────────────────────────────

def concept_markdown(concept: Concept, mode: FigureMode = "text", heading: bool = True) -> str:
    parts: list[str] = []
    if heading:
        parts.append(f"# {concept.title}")
    parts.append(f"**Kernaussage:** {concept.one_liner}")
    landkarte = ["## Landkarte"]
    if mode in ("svg", "placeholder"):
        landkarte.append(figure_markdown_spine(concept, mode))
    landkarte.append("\n".join(f"- **{level_label(s)} · {s.title}:** {s.lead}" for s in concept.sections))
    parts.append("\n\n".join(landkarte))
    for number, s in numbered(concept):
        block = [f"## {level_label(s)} · {s.title}", f"**{s.lead}**"]
        if s.kind == "wie" and (target := _serves_title(concept, s)):
            block.append(f"*Löst: Warum · {target}*")
        block.append(figure_markdown(s.figure, number, mode, s.id))
        block.append(s.body.strip())
        parts.append("\n\n".join(b for b in block if b))
    if concept.assumptions:
        parts.append("## Annahmen und offene Fragen\n\n" + "\n".join(f"- {a}" for a in concept.assumptions))
    if concept.sources:
        parts.append("## Quellen\n\n" + "\n".join(f"- {s}" for s in concept.sources))
    if concept.revision_notes:
        parts.append("## Revisionsnotizen\n\n" + "\n".join(f"- {r}" for r in concept.revision_notes))
    return "\n\n".join(parts)


def spine_levels(concept: Concept) -> list[tuple[str, list[str]]]:
    return [(KIND_LABEL[k], [s.title for s in concept.sections if s.kind == k])
            for k in KIND_ORDER if any(s.kind == k for s in concept.sections)]


def figure_markdown_spine(concept: Concept, mode: FigureMode) -> str:
    if mode == "placeholder":
        return "[[figure:spine]]"
    svg = figures.to_svg(figures.spine(spine_levels(concept)))
    return f'<div class="concept-figure-wrap" style="overflow-x:auto">{svg}</div>'


def finding_md(f: Finding) -> str:
    return f"- **{SEVERITY_LABEL[f.severity]}** · {f.area}: {f.issue}\n  *Empfehlung:* {f.recommendation}"


def challenge_log_markdown(rounds: list[Challenge]) -> str:
    log = ["## Challenge-Protokoll", "",
           "| Runde | Urteil | Score | Blocker/Major | Minor |", "|---|---|---|---|---|"]
    for i, ch in enumerate(rounds, 1):
        blocking = len(ch.blocking())
        verdict = "akzeptiert" if ch.accepted() else "überarbeiten"
        log.append(f"| {i} | {verdict} | {ch.score}/10 | {blocking} | {len(ch.findings) - blocking} |")
    if not rounds:
        log.append("| – | nicht geprüft | – | – | – |")
    if rounds and rounds[-1].findings:
        log += ["", "**Offene Befunde der letzten Runde**", *[finding_md(f) for f in rounds[-1].findings]]
    return "\n".join(log)


def final_markdown(brief: str, concept: Concept, rounds: list[Challenge], dossier: str,
                   mode: FigureMode = "text", heading: bool = True) -> str:
    """Concept + challenge log + appendix (brief, research dossier) as one Markdown document."""
    return "\n\n".join([
        concept_markdown(concept, mode, heading),
        "---",
        challenge_log_markdown(rounds),
        "---",
        f"## Anhang: Auftrag\n\n{brief}",
        f"## Anhang: Recherche-Dossier\n\n{dossier.strip()}",
        f"_{CREDIT}_",
    ])


# ── PDF ──────────────────────────────────────────────────────────────────────

def concept_pdf(brief: str, concept: Concept, rounds: list[Challenge], dossier: str) -> bytes:
    drawings = {s.id: figures.render(s.figure) for s in concept.sections}
    drawings["spine"] = figures.spine(spine_levels(concept))
    markdown = final_markdown(brief, concept, rounds, dossier, "placeholder", heading=False)
    return markdown_to_pdf(markdown, concept.title, figures={
        key: (lambda pdf, x, y, w, d=d: figures.draw_pdf(pdf, d, x, y, w, "PlexSans", clean_pdf_text),
              lambda w, d=d: d.height * w / d.width)
        for key, d in drawings.items()})


# ── Markdown → HTML (small, safe subset) ─────────────────────────────────────

_FENCE = re.compile(r"^\s*```")
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_LIST = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
_HR = re.compile(r"^\s*([-*_])\s*(\1\s*){2,}$")


def inline_html(text: str, cites: set[int] | None = None) -> str:
    """Inline Markdown → HTML. The text is escaped first: raw HTML never passes."""
    code: list[str] = []

    def keep_code(m: re.Match) -> str:
        code.append(f"<code>{m.group(1)}</code>")
        return f"\x00{len(code) - 1}\x00"

    out = escape(text, quote=True)
    out = re.sub(r"`([^`]+)`", keep_code, out)
    out = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
                 lambda m: f'<a href="{m.group(2)}" rel="noopener">{m.group(1)}</a>', out)
    out = re.sub(r'(?<!href=")(?<![">])\b(https?://[^\s<)\]]+[^\s<)\].,;:])',
                 lambda m: f'<a href="{m.group(1)}" rel="noopener">{m.group(1)}</a>', out)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)\*(?!\w)", r"<em>\1</em>", out)
    if cites:
        def link(m: re.Match) -> str:     # [3] or [1, 2] → one link per known source
            numbers = [n.strip() for n in m.group(1).split(",")]
            if not all(int(n) in cites for n in numbers):
                return m.group(0)
            return "[" + ", ".join(f'<a class="cite" href="#src-{n}">{n}</a>' for n in numbers) + "]"

        out = re.sub(r"\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\](?!\()", link, out)
    return re.sub(r"\x00(\d+)\x00", lambda m: code[int(m.group(1))], out)


def markdown_html(markdown: str, cites: set[int] | None = None, min_level: int = 3) -> str:
    """Block Markdown → HTML: headings, paragraphs, lists, quotes, tables, code, rules."""
    out: list[str] = []
    para: list[str] = []
    lists: list[tuple[str, int]] = []   # open lists: (tag, indent)
    lines = markdown.replace("\r\n", "\n").split("\n")

    def flush_para() -> None:
        if para:
            out.append(f"<p>{inline_html(' '.join(para), cites)}</p>")
            para.clear()

    def close_lists(indent: int = -1) -> None:
        while lists and lists[-1][1] > indent:
            out.append(f"</li></{lists.pop()[0]}>")

    i = 0
    while i < len(lines):
        line = lines[i]
        if _FENCE.match(line):
            flush_para(), close_lists()
            body = []
            i += 1
            while i < len(lines) and not _FENCE.match(lines[i]):
                body.append(lines[i])
                i += 1
            out.append(f"<pre><code>{escape(chr(10).join(body))}</code></pre>")
        elif not line.strip():
            flush_para()
            if not (i + 1 < len(lines) and _LIST.match(lines[i + 1])):
                close_lists()
        elif m := _HEADING.match(line):
            flush_para(), close_lists()
            level = min(6, max(min_level, len(m.group(1)) + min_level - 2))
            out.append(f"<h{level}>{inline_html(m.group(2), cites)}</h{level}>")
        elif _HR.match(line):
            flush_para(), close_lists()
            out.append("<hr>")
        elif line.lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?[\s:|-]+\|", lines[i + 1]):
            flush_para(), close_lists()

            def cells(row: str) -> list[str]:
                return [c.strip() for c in row.strip().strip("|").split("|")]

            head = "".join(f"<th>{inline_html(c, cites)}</th>" for c in cells(line))
            rows = []
            i += 2
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append("<tr>" + "".join(f"<td>{inline_html(c, cites)}</td>" for c in cells(lines[i])) + "</tr>")
                i += 1
            out.append(f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead>'
                       f'<tbody>{"".join(rows)}</tbody></table></div>')
            continue
        elif line.lstrip().startswith(">"):
            flush_para(), close_lists()
            quote = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                quote.append(lines[i].lstrip()[1:].lstrip())
                i += 1
            out.append(f"<blockquote>{markdown_html(chr(10).join(quote), cites, min_level)}</blockquote>")
            continue
        elif m := _LIST.match(line):
            flush_para()
            indent = len(m.group(1).replace("\t", "  "))
            tag = "ol" if m.group(2)[0].isdigit() else "ul"
            if lists and indent > lists[-1][1]:
                out.append(f"<{tag}><li>")
                lists.append((tag, indent))
            else:
                close_lists(indent)
                if lists and lists[-1][1] == indent and lists[-1][0] == tag:
                    out.append("</li><li>")
                else:
                    close_lists(indent - 1)
                    out.append(f"<{tag}><li>")
                    lists.append((tag, indent))
            out.append(inline_html(m.group(3), cites))
        elif lists and line.startswith(" "):
            out.append(" " + inline_html(line.strip(), cites))   # continuation of a list item
        else:
            close_lists()
            para.append(line.strip())
        i += 1
    flush_para(), close_lists()
    return "\n".join(out)


# ── HTML document ────────────────────────────────────────────────────────────

@cache
def _asset_b64(relative: str) -> str:
    return base64.b64encode((UI_DIR / relative).read_bytes()).decode("ascii")


@cache
def _tokens_css() -> str:
    return (UI_DIR / "css" / "variables.css").read_text(encoding="utf-8").replace("\r\n", "\n")


def _font_faces() -> str:
    faces = [("Regular", 400), ("Medium", 500), ("SemiBold", 600)]
    return "\n".join(
        f'@font-face{{font-family:"IBM Plex Sans";font-style:normal;font-weight:{weight};font-display:swap;'
        f'src:url(data:font/woff2;base64,{_asset_b64(f"fonts/IBMPlexSans-{name}.woff2")}) format("woff2")}}'
        for name, weight in faces)


_CSS = """
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;font-family:var(--font-body);font-weight:400;font-size:1rem;line-height:1.6;
  color:var(--MAIN-TEXT-color);background:var(--MAIN-BG-color)}
a{color:var(--MAIN-LINK-color)}
a:hover{color:var(--MAIN-LINK-HOVER-color)}
.topbar{position:sticky;top:0;z-index:5;height:var(--header-height);display:flex;align-items:center;gap:1rem;
  padding:0 1.25rem;background:var(--TOP-BAR-color);border-bottom:1px solid var(--MENU-BORDER-color)}
.brand{display:flex;align-items:center;gap:.6rem;font-weight:600;font-size:1.1rem;color:var(--MAIN-TITLES-color);
  text-decoration:none;white-space:nowrap}
.brand img{width:34px;height:34px}
.brand .tld{color:var(--MAIN-TEXT-color);font-weight:400}
.topbar .doc{color:var(--MENU-TEXT-color);font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
  padding-left:1rem;border-left:1px solid var(--WIDGET-BORDER-color)}
.topbar .spacer{flex:1}
.tb{font:inherit;font-weight:500;font-size:.9rem;background:var(--MENU-BG-color);color:var(--MENU-TEXT-color);
  border:1px solid var(--WIDGET-BORDER-color);border-radius:6px;padding:.35rem .75rem;cursor:pointer;white-space:nowrap}
.tb:hover{background:var(--MENU-HOVER-BG-color)}
.tb[aria-pressed="true"]{border-color:var(--MENU-SELECT-BAR-color);color:var(--MENU-SELECT-TEXT-color)}
.tb:focus-visible,#sidebar a:focus-visible{outline:2px solid var(--MENU-SELECT-BAR-color);outline-offset:2px}
.shell{display:grid;grid-template-columns:var(--sidebar-width) minmax(0,1fr)}
#sidebar{position:sticky;top:var(--header-height);height:calc(100vh - var(--header-height));overflow:auto;
  background:var(--MENU-BG-color);border-right:1px solid var(--MENU-BORDER-color);padding:.75rem 0 2rem}
#sidebar .group{margin:1rem 1.25rem .3rem;font-size:.75rem;font-weight:600;letter-spacing:.08em;
  text-transform:uppercase;color:var(--MENU-TEXT-color)}
#sidebar a{position:relative;display:block;padding:.45rem 1.25rem .45rem 1.6rem;color:var(--MENU-TEXT-color);
  text-decoration:none;font-weight:500;font-size:.92rem;line-height:1.35;
  transition:background-color var(--transition-fast),color var(--transition-fast)}
#sidebar a:hover{background:var(--MENU-HOVER-BG-color)}
#sidebar a:active{background:var(--MENU-PRESSED-BG-color)}
#sidebar a::before{content:"";position:absolute;left:4px;top:7px;bottom:7px;width:4px;border-radius:8px;
  background:var(--MENU-SELECT-BAR-color);transform:scaleY(0);transition:transform var(--transition-fast)}
#sidebar a.active{color:var(--MENU-SELECT-TEXT-color)}
#sidebar a.active::before{transform:scaleY(1)}
main{width:100%;max-width:calc(var(--content-max-width) + 5rem);padding:2.25rem 2.5rem 4rem}
h1,h2,h3,h4{font-family:var(--font-heading);font-weight:600;color:var(--MAIN-TITLES-color);line-height:1.25}
h1{font-size:2.2rem;margin:.25rem 0 .75rem}
h2{font-size:1.6rem;margin:.2rem 0 .6rem}
h3{font-size:1.2rem;margin:1.5rem 0 .5rem}
h4{font-size:1.05rem;margin:1.25rem 0 .4rem}
.eyebrow,.kicker{margin:0;font-size:.75rem;font-weight:600;letter-spacing:.08em;text-transform:uppercase;
  color:var(--MENU-SELECT-TEXT-color)}
.one-liner{font-size:1.2rem;margin:0 0 1rem}
.chips{display:flex;flex-wrap:wrap;gap:.5rem;margin:0 0 1.5rem;padding:0;list-style:none}
.chips li{font-size:.85rem;font-weight:500;padding:.2rem .65rem;border-radius:999px;
  border:1px solid var(--WIDGET-BORDER-color);background:var(--WIDGET-BG-color)}
.chips li.ok{border-color:var(--NOTICE-TIP-BORDER);background:var(--NOTICE-TIP-BG)}
.chips li.warn{border-color:var(--NOTICE-CAUTION-BORDER);background:var(--NOTICE-CAUTION-BG)}
section.part{margin-top:2.75rem;padding-top:1.5rem;border-top:1px solid var(--HR-color);
  scroll-margin-top:calc(var(--header-height) + 1rem)}
.lead{font-size:1.12rem;margin:.25rem 0 .75rem}
.serves{font-size:.9rem;margin:0 0 .75rem;color:var(--MENU-TEXT-color)}
figure{margin:1.25rem 0 1.5rem;padding:1rem 1rem .85rem;border:1px solid var(--WIDGET-BORDER-color);border-radius:8px;
  background:var(--MAIN-BG-color)}
figure .scroll{overflow-x:auto}
figcaption{margin-top:.6rem;font-size:.92rem;color:var(--MENU-TEXT-color)}
figcaption strong{color:var(--MAIN-TEXT-color);font-weight:600}
.map ol{list-style:none;margin:1rem 0 0;padding:0;counter-reset:none}
.map li{display:grid;grid-template-columns:6.5rem minmax(0,1fr);gap:.75rem;padding:.55rem 0;
  border-bottom:1px solid var(--HR-color)}
.map li .lvl{font-size:.75rem;font-weight:600;letter-spacing:.08em;text-transform:uppercase;
  color:var(--MENU-SELECT-TEXT-color);padding-top:.2rem}
.map li a{font-weight:600;text-decoration:none}
.detail{margin-top:.5rem}
body.leads-only .detail{display:none}
.notice{border-left:4px solid var(--NOTICE-TIP-BORDER);background:var(--NOTICE-TIP-BG);padding:.75rem 1rem;
  border-radius:4px;margin:1rem 0}
.notice.warn{border-left-color:var(--NOTICE-CAUTION-BORDER);background:var(--NOTICE-CAUTION-BG)}
.notice.note{border-left-color:var(--NOTICE-NOTE-BORDER);background:var(--NOTICE-NOTE-BG)}
blockquote{margin:1rem 0;padding:.25rem 1rem;border-left:4px solid var(--WIDGET-BORDER-color);
  color:var(--MENU-TEXT-color)}
code{font-family:var(--font-mono);font-size:.88em;background:var(--code-inline-bg);padding:.05em .3em;border-radius:3px}
pre{background:var(--CODE-BLOCK-BG);color:var(--CODE-BLOCK-TEXT);padding:1rem;border-radius:6px;overflow:auto}
pre code{background:none;color:inherit;padding:0}
.table-wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:.92rem;margin:1rem 0}
th,td{border:1px solid var(--WIDGET-BORDER-color);padding:.4rem .6rem;text-align:left;vertical-align:top}
th{background:var(--WIDGET-BG-color);font-weight:600}
.sources li{margin:.3rem 0;overflow-wrap:anywhere}
.sources li:target{background:var(--NOTICE-TIP-BG)}
a.cite{font-size:.85em;text-decoration:none;font-weight:500}
details{margin:1rem 0;border:1px solid var(--WIDGET-BORDER-color);border-radius:8px;padding:.5rem 1rem}
details summary{cursor:pointer;font-weight:600;color:var(--MAIN-TITLES-color)}
.prewrap{white-space:pre-wrap}
footer{margin-top:3rem;padding:1.25rem 0;border-top:1px solid var(--HR-color);font-size:.85rem;
  color:var(--FOOTER-TEXT-color)}
@media (max-width:960px){.shell{display:block}#sidebar{display:none}main{padding:1.25rem 1rem 3rem}
  .topbar .doc{display:none}}
@media (max-width:520px){.topbar{gap:.5rem;padding:0 .75rem}.brand span{display:none}.tb{padding:.3rem .55rem}}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}#sidebar a,#sidebar a::before{transition:none}}
@media print{.topbar,#sidebar,.tb{display:none}.shell{display:block}main{max-width:none;padding:0}
  details{border:none}body.leads-only .detail{display:block}}
"""

_HEAD_JS = """(function(){var t=null;try{t=localStorage.getItem("ge-theme")}catch(e){}
if(!t){t=window.matchMedia&&matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"}
document.documentElement.setAttribute("data-theme",t)})();"""

_BODY_JS = """(function(){
var root=document.documentElement,theme=document.getElementById("theme-toggle"),
leads=document.getElementById("leads-toggle");
function label(){var d=root.getAttribute("data-theme")==="dark";theme.textContent=d?"Hell":"Dunkel";
theme.setAttribute("aria-label",d?"Helles Farbschema":"Dunkles Farbschema")}
label();
theme.addEventListener("click",function(){var t=root.getAttribute("data-theme")==="dark"?"light":"dark";
root.setAttribute("data-theme",t);try{localStorage.setItem("ge-theme",t)}catch(e){}label()});
leads.addEventListener("click",function(){var on=document.body.classList.toggle("leads-only");
leads.setAttribute("aria-pressed",on?"true":"false")});
var links=[].slice.call(document.querySelectorAll("#sidebar a")),map={};
links.forEach(function(a){map[a.getAttribute("href").slice(1)]=a});
if("IntersectionObserver" in window){var io=new IntersectionObserver(function(es){es.forEach(function(e){
if(e.isIntersecting&&map[e.target.id]){links.forEach(function(a){a.classList.remove("active");
a.removeAttribute("aria-current")});map[e.target.id].classList.add("active");
map[e.target.id].setAttribute("aria-current","true")}})},{rootMargin:"-20% 0px -70% 0px"});
document.querySelectorAll("main [id]").forEach(function(s){if(map[s.id])io.observe(s)})}
})();"""


def _figure_html(f: Figure, number: int, key: str, cites: set[int]) -> str:
    svg = figures.to_svg(figures.render(f), uid=f"fig-{key}")
    return (f'<figure><div class="scroll" tabindex="0" role="region" '
            f'aria-label="Abbildung {number}: {escape(f.title)}">{svg}</div>'
            f"<figcaption><strong>Abbildung {number}: {escape(f.title)}.</strong> "
            f"{inline_html(f.caption, cites)}</figcaption></figure>")


def _source_number(entry: str) -> int | None:
    m = re.match(r"\s*\[(\d{1,3})\]", entry)
    return int(m.group(1)) if m else None


def _chips(rounds: list[Challenge], created: datetime) -> str:
    last = rounds[-1] if rounds else None
    if last is None:
        status = '<li class="warn">nicht geprüft</li>'
    elif last.accepted():
        status = f'<li class="ok">akzeptiert nach {len(rounds)} Runde(n)</li><li>Score {last.score}/10</li>'
    else:
        status = (f'<li class="warn">{len(last.blocking())} offene Blocker/Major-Befunde</li>'
                  f"<li>Score {last.score}/10</li>")
    return f'<ul class="chips">{status}<li>{created:%d.%m.%Y}</li></ul>'


def _challenge_log_html(rounds: list[Challenge], cites: set[int]) -> str:
    rows = "".join(
        f"<tr><td>{i}</td><td>{'akzeptiert' if ch.accepted() else 'überarbeiten'}</td><td>{ch.score}/10</td>"
        f"<td>{len(ch.blocking())}</td><td>{len(ch.findings) - len(ch.blocking())}</td></tr>"
        for i, ch in enumerate(rounds, 1)) or '<tr><td colspan="5">nicht geprüft</td></tr>'
    html = ('<div class="table-wrap"><table><thead><tr><th>Runde</th><th>Urteil</th><th>Score</th>'
            f"<th>Blocker/Major</th><th>Minor</th></tr></thead><tbody>{rows}</tbody></table></div>")
    if rounds and rounds[-1].summary:
        html += f'<p>{inline_html(rounds[-1].summary, cites)}</p>'
    if rounds and rounds[-1].findings:
        items = "".join(
            f"<li><strong>{SEVERITY_LABEL[f.severity]}</strong> · {escape(f.area)}: {inline_html(f.issue, cites)}"
            f"<br><em>Empfehlung:</em> {inline_html(f.recommendation, cites)}</li>" for f in rounds[-1].findings)
        html += f"<h3>Offene Befunde der letzten Runde</h3><ul>{items}</ul>"
    return html


def concept_html(brief: str, concept: Concept, rounds: list[Challenge], dossier: str,
                 created: datetime | None = None) -> str:
    """The concept as one self-contained HTML file in the greenEagle.cloud corporate design."""
    created = created or datetime.now()
    cites = {n for s in concept.sources if (n := _source_number(s)) is not None}
    nav: list[str] = []
    for kind in KIND_ORDER:
        entries = [s for s in concept.sections if s.kind == kind]
        if entries:
            nav.append(f'<p class="group">{KIND_LABEL[kind]}</p>')
            nav += [f'<a href="#{s.id}">{escape(s.title)}</a>' for s in entries]
    nav.append('<p class="group">Anhang</p>')
    nav += ['<a href="#quellen">Quellen</a>', '<a href="#challenge">Challenge-Protokoll</a>',
            '<a href="#anhang">Auftrag und Dossier</a>']

    map_items = "".join(
        f'<li><span class="lvl">{level_label(s)}</span><span><a href="#{s.id}">{escape(s.title)}</a><br>'
        f"{inline_html(s.lead, cites)}</span></li>" for s in concept.sections)
    spine_svg = figures.to_svg(figures.spine(spine_levels(concept)), uid="fig-spine")

    sections = []
    for number, s in numbered(concept):
        serves = ""
        if s.kind == "wie" and (target := _serves_title(concept, s)):
            serves = f'<p class="serves">Löst: <a href="#{s.serves}">↑ Warum · {escape(target)}</a></p>'
        sections.append(
            f'<section class="part kind-{s.kind}" id="{s.id}" aria-labelledby="{s.id}-h">'
            f'<p class="kicker">{level_label(s)}</p><h2 id="{s.id}-h">{escape(s.title)}</h2>'
            f'<p class="lead">{inline_html(s.lead, cites)}</p>{serves}'
            f"{_figure_html(s.figure, number, s.id, cites)}"
            f'<div class="detail">{markdown_html(s.body, cites)}</div></section>')

    extra = ""
    if concept.assumptions:
        extra += ('<section class="part" id="annahmen"><h2>Annahmen und offene Fragen</h2><ul>'
                  + "".join(f"<li>{inline_html(a, cites)}</li>" for a in concept.assumptions) + "</ul></section>")
    if concept.revision_notes:
        extra += ('<section class="part" id="revision"><h2>Revisionsnotizen</h2><ul>'
                  + "".join(f"<li>{inline_html(r, cites)}</li>" for r in concept.revision_notes) + "</ul></section>")
    sources = "".join(
        f'<li id="src-{n}">{inline_html(s)}</li>' if (n := _source_number(s)) else f"<li>{inline_html(s)}</li>"
        for s in concept.sources) or "<li>Keine Quellen angegeben.</li>"

    return f"""<!DOCTYPE html>
<html lang="de" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(concept.title)}</title>
<script>{_HEAD_JS}</script>
<style>
{_font_faces()}
{_tokens_css()}
{_CSS}
</style>
</head>
<body>
<header class="topbar">
<a class="brand" href="#top"><img src="data:image/svg+xml;base64,{_asset_b64("img/GEC.svg")}" alt="">
<span>greenEagle<span class="tld">.cloud</span></span></a>
<span class="doc">Concept Team · {escape(concept.title)}</span>
<span class="spacer"></span>
<button class="tb" id="leads-toggle" type="button" aria-pressed="false">Nur Leitsätze</button>
<button class="tb" id="theme-toggle" type="button">Dunkel</button>
</header>
<div class="shell">
<nav id="sidebar" aria-label="Abschnitte">{"".join(nav)}</nav>
<main id="top">
<p class="eyebrow">Lösungskonzept</p>
<h1>{escape(concept.title)}</h1>
<p class="one-liner">{inline_html(concept.one_liner, cites)}</p>
{_chips(rounds, created)}
<section class="map" aria-labelledby="map-h">
<h2 id="map-h">Landkarte</h2>
<figure><div class="scroll" tabindex="0" role="region" aria-label="Aufbau des Konzepts">{spine_svg}</div>
<figcaption><strong>Aufbau.</strong> Erst das Warum, dann das Was als Blackbox, dann das Wie Schritt für Schritt,
zuletzt die Grenzen. Jeder Abschnitt beginnt mit seinem Leitsatz; «Nur Leitsätze» blendet die Details aus.
</figcaption></figure>
<ol>{map_items}</ol>
</section>
{"".join(sections)}
{extra}
<section class="part sources" id="quellen"><h2>Quellen</h2><ul>{sources}</ul></section>
<section class="part" id="challenge"><h2>Challenge-Protokoll</h2>{_challenge_log_html(rounds, cites)}</section>
<section class="part" id="anhang"><h2>Anhang</h2>
<details><summary>Auftrag</summary><p class="prewrap">{escape(brief)}</p></details>
<details><summary>Recherche-Dossier</summary>{markdown_html(dossier, None, 3)}</details>
</section>
<footer>{escape(CREDIT)} Erstellt am {created:%d.%m.%Y %H:%M}. greenEagle.cloud</footer>
</main>
</div>
<script>{_BODY_JS}</script>
</body>
</html>
"""
