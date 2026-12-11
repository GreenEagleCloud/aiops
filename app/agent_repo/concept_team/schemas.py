"""Data contract of the challenger (structured output, read by the workflow code)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["blocker", "major", "minor"]

# Findings of these severities send the concept back to the architect.
BLOCKING_SEVERITIES: frozenset[str] = frozenset({"blocker", "major"})


class Finding(BaseModel):
    severity: Severity = Field(description="blocker: concept fails without a fix; major: substantial gap; "
                                           "minor: improvement, does not block acceptance")
    area: str = Field(description="e.g. evidence, feasibility, costs, risks, assumptions, completeness, alternatives")
    issue: str = Field(description="What is wrong or missing, concrete and verifiable")
    recommendation: str = Field(description="What the architect should change")


class Challenge(BaseModel):
    verdict: Literal["ACCEPT", "REVISE"]
    score: int = Field(ge=1, le=10, description="Overall quality of the concept, 1 (unusable) to 10 (excellent)")
    summary: str = Field(description="Two to three sentences: overall judgement")
    strengths: list[str] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    resolved: list[str] = Field(default_factory=list,
                                description="Findings of the previous round that the revision resolved")

    def blocking(self) -> list[Finding]:
        return [f for f in self.findings if f.severity in BLOCKING_SEVERITIES]

    def accepted(self) -> bool:
        """The rule lives in code: ACCEPT only counts without blocker/major findings."""
        return self.verdict == "ACCEPT" and not self.blocking()


# ── Data contract of the concept architect ───────────────────────────────────
# The architect returns the concept as structured data (output_schema=Concept):
# the LLM supplies the content and the figure data, the code draws the figures
# (figures.py) and builds Markdown, HTML and PDF from it (document.py).

Kind = Literal["warum", "was", "wie", "grenzen"]

FigureType = Literal["beforeafter", "pressure", "blackbox", "flow", "cycle", "timeline", "stack",
                     "matrix", "compare"]


class FigureItem(BaseModel):
    label: str = Field(description="Short name of the element, at most 5 words")
    detail: str = Field(default="", description="Optional short explanation, at most 12 words")
    value: float | None = Field(default=None, description="Number from the dossier (pressure, compare, "
                                                         "timeline duration); null if the dossier has none")
    unit: str = Field(default="", description="Unit of value, e.g. 'h/Monat', 'CHF', '%', 'Wochen'")
    before: str = Field(default="", description="beforeafter only: the situation today / without the solution")
    after: str = Field(default="", description="beforeafter only: the situation with the solution")
    group: str = Field(default="", description="blackbox only: 'in' (input), 'out' (output) or 'core' "
                                               "(capability inside the boundary)")
    accent: bool = Field(default=False, description="Highlight this element (recommended option, the part "
                                                    "the concept changes)")


class Figure(BaseModel):
    type: FigureType = Field(description="warum: beforeafter|pressure; was: blackbox; "
                                         "wie: flow|cycle|timeline|stack; grenzen: matrix|compare")
    title: str = Field(description="What the figure shows, one short sentence")
    caption: str = Field(description="One or two sentences: the relationship the reader should see, "
                                     "with source numbers [n] for numbers")
    items: list[FigureItem] = Field(description="The elements of the figure (see the type rules)")
    left_label: str = Field(default="", description="beforeafter: heading of the 'before' column")
    right_label: str = Field(default="", description="beforeafter: heading of the 'after' column")
    center: str = Field(default="", description="blackbox: name of the solution; cycle: what the cycle "
                                                "keeps going")
    x_label: str = Field(default="", description="matrix: horizontal axis, low → high")
    y_label: str = Field(default="", description="matrix: vertical axis, low → high")


class Section(BaseModel):
    id: str = Field(description="Short unique slug, e.g. 'warum-kosten'")
    kind: Kind = Field(description="Level of the ladder: warum, was, wie, grenzen")
    title: str = Field(description="Section heading")
    lead: str = Field(description="One or two sentences: why this section matters, with source numbers [n]")
    serves: str = Field(default="", description="wie only: id of the warum section this mechanism solves")
    figure: Figure = Field(description="The introductory figure of the section")
    body: str = Field(description="Details in Markdown (paragraphs, bullet lists, **bold**, ### sub-headings; "
                                  "no tables, no images), keep the source numbers [n]")


class Concept(BaseModel):
    title: str = Field(description="Title of the concept")
    one_liner: str = Field(description="The whole why in one sentence")
    sections: list[Section] = Field(description="The ladder: warum+ → was → wie+ → grenzen+")
    sources: list[str] = Field(default_factory=list,
                               description="One entry per source: '[n] Title – URL', numbers as in the dossier")
    assumptions: list[str] = Field(default_factory=list,
                                   description="Assumptions and open questions not covered by the dossier")
    revision_notes: list[str] = Field(default_factory=list,
                                      description="Revision rounds only: one entry per finding, how it was "
                                                  "handled or why not")
