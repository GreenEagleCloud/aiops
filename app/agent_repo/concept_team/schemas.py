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
