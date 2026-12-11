"""Concept documents: ladder rules, figures (SVG + PDF), HTML, PDF and Markdown (offline)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import pytest

from app.agent_repo.concept_team import document, figures, ladder
from app.agent_repo.concept_team.schemas import Challenge, Concept, Figure
from tests.concept_sample import sample_concept, sample_concept_dict

SVG = "{http://www.w3.org/2000/svg}"
HEX = re.compile(r"#[0-9a-fA-F]{3,6}\b")


def _figure(type_: str, items: list[dict], **kw) -> Figure:
    return Figure.model_validate({"type": type_, "title": "T", "caption": "C", "items": items, **kw})


# ── Ladder ───────────────────────────────────────────────────────────────────

def test_normalize_sorts_the_ladder_and_resolves_serves():
    data = sample_concept_dict()
    data["sections"].reverse()                          # Grenzen first
    data["sections"][0]["id"] = data["sections"][1]["id"]  # duplicate id
    c = ladder.normalize(Concept.model_validate(data))
    kinds = [s.kind for s in c.sections]
    assert kinds == sorted(kinds, key=ladder.KIND_ORDER.index)
    assert len({s.id for s in c.sections}) == len(c.sections)
    assert next(s for s in c.sections if s.title == "Betrieb und Verbesserung").serves == "warum-kosten"


def test_complete_sample_has_no_structure_findings():
    assert ladder.structure_findings(ladder.normalize(sample_concept())) == []


def test_structure_findings_name_each_broken_rule():
    data = sample_concept_dict()
    data["sections"] = [s for s in data["sections"] if s["kind"] != "was"]
    data["sections"][0]["figure"]["type"] = "flow"       # warum with a mechanism figure
    data["sections"][0]["lead"] = " "
    data["sections"][2]["serves"] = "gibt-es-nicht"
    issues = [f.issue for f in ladder.structure_findings(ladder.normalize(Concept.model_validate(data)))]
    assert any("«Was» fehlt" in i for i in issues)
    assert any("Typ «flow»" in i for i in issues)
    assert any("keinen Leitsatz" in i for i in issues)
    assert any("kein Problem, das er löst" in i for i in issues)


def test_mixed_units_on_one_axis_are_a_major_finding():
    data = sample_concept_dict()
    data["sections"][1]["figure"]["items"][0]["unit"] = "CHF"
    findings = ladder.structure_findings(ladder.normalize(Concept.model_validate(data)))
    assert [f.severity for f in findings] == ["major"] and "verschiedenen Einheiten (CHF, h)" in findings[0].issue


def test_blackbox_without_name_shows_the_concept_title():
    data = sample_concept_dict()
    data["sections"][2]["figure"]["center"] = ""
    assert ladder.normalize(Concept.model_validate(data)).sections[2].figure.center == "KI-Helpdesk"


def test_wrap_breaks_compounds_at_their_hyphens():
    assert figures.wrap("Mitarbeiter-Anfrage per Chat", 140, 13, 600) == ["Mitarbeiter-", "Anfrage per Chat"]
    assert figures.wrap("x" * 50, 100, 13, 400, max_lines=2)[-1].endswith("…")


def test_structure_findings_block_acceptance():
    data = sample_concept_dict()
    data["sections"] = [s for s in data["sections"] if s["kind"] != "grenzen"]
    ch = Challenge(verdict="ACCEPT", score=9, summary="gut")
    merged = ladder.with_structure_findings(ch, ladder.normalize(Concept.model_validate(data)))
    assert ch.accepted() and not merged.accepted()
    assert merged.findings[-1].area == ladder.STRUCTURE_AREA


# ── Figures ──────────────────────────────────────────────────────────────────

def _check_svg(svg: str) -> ET.Element:
    root = ET.fromstring(svg)
    assert root.get("role") == "img" and root.find(f"{SVG}title") is not None
    _, _, w, h = map(float, root.get("viewBox").split())
    for text in root.iter(f"{SVG}text"):
        x, y = float(text.get("x")), float(text.get("y"))
        size = float(re.search(r"font-size:([\d.]+)px", text.get("style")).group(1))
        weight = int(re.search(r"font-weight:(\d+)", text.get("style")).group(1))
        width = len(text.text) * figures.char_width(size, weight)
        left = x - {"start": 0, "middle": width / 2, "end": width}[text.get("text-anchor")]
        assert 0 <= left and left + width <= w + 1 and 0 < y <= h, (text.text, left, width, y, w, h)
    assert not HEX.search(svg), "colours only as design tokens"
    return root


@pytest.mark.parametrize("section", sample_concept().sections, ids=lambda s: s.figure.type)
def test_every_figure_type_renders_valid_svg(section):
    d = figures.render(section.figure)
    root = _check_svg(figures.to_svg(d, "t"))
    labels = {t.text for t in root.iter(f"{SVG}text")}
    for item in section.figure.items:            # every element is named inside the figure
        assert any(item.label in (label or "") for label in labels), item.label


def test_long_texts_wrap_and_stay_inside_the_figure():
    long = "Ein sehr langer Bezeichner mit Donaudampfschifffahrtsgesellschaftskapitän " * 4
    for type_ in ("flow", "beforeafter", "blackbox", "cycle", "timeline", "stack", "matrix", "compare", "pressure"):
        items = [{"label": long, "detail": long, "before": long, "after": long, "group": g}
                 for g in ("in", "out", "core", "in", "out")]
        _check_svg(figures.to_svg(figures.render(_figure(type_, items, center=long)), "t"))


@pytest.mark.parametrize("type_", ["flow", "cycle", "matrix", "compare", "pressure", "timeline", "blackbox"])
def test_odd_data_never_raises(type_):
    for items in ([], [{"label": ""}], [{"label": "A", "value": -3}], [{"label": "A", "value": 0, "unit": "x"}]):
        _check_svg(figures.to_svg(figures.render(_figure(type_, items)), "t"))


def test_bars_without_comparable_numbers_are_drawn_schematically():
    mixed = _figure("compare", [{"label": "A", "value": 3, "unit": "CHF"}, {"label": "B", "value": 4, "unit": "h"}])
    texts = [s.text for s in figures.render(mixed).shapes if isinstance(s, figures.Text)]
    assert any("Schematisch" in t for t in texts)


def test_recommended_largest_option_stays_inside_the_figure():
    f = _figure("compare", [{"label": "A", "value": 1234567, "unit": "CHF", "accent": True},
                            {"label": "B", "value": 5, "unit": "CHF"}])
    _check_svg(figures.to_svg(figures.render(f), "t"))


def test_bar_length_follows_the_values():
    d = figures.render(_figure("compare", [{"label": "A", "value": 10, "unit": "h"},
                                           {"label": "B", "value": 5, "unit": "h"}]))
    bars = [s for s in d.shapes if isinstance(s, figures.Rect) and s.stroke is None]
    assert bars[0].w == pytest.approx(2 * bars[1].w)


def test_pdf_colours_come_from_the_design_tokens():
    colors = figures.light_colors()
    assert set(colors) == set(figures.TOKENS)
    assert colors["accent"] == (0x23, 0xA3, 0x3F)       # --MENU-SELECT-BAR-color, light theme
    assert colors["text"] == (0x22, 0x2F, 0x3E)         # --BRAND-NAVY


# ── Documents ────────────────────────────────────────────────────────────────

ROUNDS = [Challenge(verdict="ACCEPT", score=8, summary="Gut [1].")]


def test_html_document_follows_the_corporate_design():
    html = document.concept_html("Auftrag <b>", ladder.normalize(sample_concept()), ROUNDS, "## Dossier\n- a")
    assert html.startswith("<!DOCTYPE html>") and '<html lang="de"' in html
    assert "greenEagle<span class=\"tld\">.cloud</span>" in html
    assert 'font-family:"IBM Plex Sans"' in html and "fonts.googleapis" not in html
    assert not re.search(r'<(link|script)[^>]+(href|src)="https?://', html), "no CDN"
    assert "Auftrag &lt;b&gt;" in html                 # user text is escaped
    css = html.split("<style>")[1].split("</style>")[0]
    tokens_end = css.index("color-scheme: dark;")
    assert not HEX.search(css[tokens_end:]), "hex values only in the token block"
    # Ladder: map before the sections, sections in order, lead before figure before details.
    order = [html.index(f'id="{s.id}"') for s in ladder.normalize(sample_concept()).sections]
    assert html.index('id="map-h"') < order[0] and order == sorted(order)
    first = html[order[0]:order[1]]
    assert first.index('class="lead"') < first.index("<figure") < first.index('class="detail"')
    assert 'Löst: <a href="#warum-last">' in html
    assert html.count("<svg") == 10


def test_markdown_file_describes_the_figures_in_text():
    md = document.final_markdown("Auftrag", ladder.normalize(sample_concept()), ROUNDS, "Dossier")
    assert "<svg" not in md and "[[figure" not in md
    assert "> **Abbildung 3: Der Helpdesk als Blackbox**" in md and "> - Eingabe: Chat-Anfrage" in md
    assert "> - Eigenentwicklung (18'000 CHF) (empfohlen)" in md


def test_pdf_contains_the_drawn_figures():
    pdf = document.concept_pdf("Auftrag", ladder.normalize(sample_concept()), ROUNDS, "| a | b |\n|---|---|\n| 1 | 2 |")
    assert pdf.startswith(b"%PDF") and len(pdf) > 10_000


def test_markdown_html_escapes_raw_html_and_links_citations():
    html = document.markdown_html("Text <script>x</script> [1] und [9]\n\n- a\n  - b\n- c", cites={1})
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert '[<a class="cite" href="#src-1">1</a>]' in html and "[9]" in html
    both = document.inline_html("siehe [1, 2] und [1, 7]", cites={1, 2})
    assert 'href="#src-1">1</a>, <a class="cite" href="#src-2">2</a>]' in both and "[1, 7]" in both
    assert html.count("<ul>") == 2
