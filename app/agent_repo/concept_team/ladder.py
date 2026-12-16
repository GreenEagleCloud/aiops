"""The concept's ladder Warum → Was → Wie → Grenzen, enforced in code.

The architect writes the content, this module checks the structure:

- ``normalize`` repairs what code can repair without judgement: unique slug ids,
  sections sorted into ladder order, ``serves`` written as a slug.
- ``structure_findings`` reports what only the architect can fix (a missing
  level, a mechanism that solves no stated problem, a figure that does not fit
  its level). The workflow adds these findings to the challenger's verdict, so
  the acceptance rule (no blocker/major) also covers the structure.
"""

from __future__ import annotations

import re
import unicodedata

from app.agent_repo.concept_team.schemas import Challenge, Concept, Finding, Kind

KIND_ORDER: tuple[Kind, ...] = ("warum", "was", "wie", "grenzen")

KIND_LABEL: dict[str, str] = {"warum": "Warum", "was": "Was", "wie": "Wie", "grenzen": "Grenzen"}

# What the reader needs at each level, and the figure type that shows it.
FIGURE_TYPES: dict[str, frozenset[str]] = {
    "warum": frozenset({"beforeafter", "pressure"}),    # what breaks without the solution
    "was": frozenset({"blackbox"}),                     # the solution at black-box level
    "wie": frozenset({"flow", "cycle", "timeline", "stack"}),  # the mechanism step by step
    "grenzen": frozenset({"matrix", "compare"}),        # what it costs, where it stops
}

STRUCTURE_AREA = "Struktur (Code-Prüfung)"


def slug(text: str, fallback: str = "abschnitt") -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:48].strip("-") or fallback


def normalize(concept: Concept) -> Concept:
    """Unique slug ids and ladder order (stable within a level)."""
    c = concept.model_copy(deep=True)
    renamed: dict[str, str] = {}
    seen: set[str] = set()
    for s in c.sections:
        base = slug(s.id or s.title, s.kind)
        new, i = base, 2
        while new in seen:
            new, i = f"{base}-{i}", i + 1
        seen.add(new)
        renamed.setdefault(s.id, new)
        renamed.setdefault(slug(s.id), new)
        s.id = new
    for s in c.sections:
        if s.serves:
            s.serves = renamed.get(s.serves) or renamed.get(slug(s.serves)) or slug(s.serves)
    for s in c.sections:
        if s.figure.type == "blackbox" and not s.figure.center.strip():
            s.figure.center = c.title               # the black box is the solution itself
    c.sections.sort(key=lambda s: KIND_ORDER.index(s.kind))
    return c


def _finding(issue: str, recommendation: str, severity: str = "major") -> Finding:
    return Finding(severity=severity, area=STRUCTURE_AREA, issue=issue, recommendation=recommendation)


def structure_findings(concept: Concept) -> list[Finding]:
    """Ladder rules the concept violates (expects a normalized concept)."""
    findings: list[Finding] = []
    kinds = [s.kind for s in concept.sections]
    for kind in KIND_ORDER:
        if kind not in kinds:
            findings.append(_finding(
                f"Die Stufe «{KIND_LABEL[kind]}» fehlt.",
                f"Mindestens einen Abschnitt der Stufe «{KIND_LABEL[kind]}» ergänzen "
                f"(Leiter: Warum → Was → Wie → Grenzen)."))
    if kinds.count("was") > 1:
        findings.append(_finding("Es gibt mehr als einen «Was»-Abschnitt.",
                                 "Die Lösung in genau einem «Was»-Abschnitt als Blackbox beschreiben.", "minor"))
    why_ids = {s.id for s in concept.sections if s.kind == "warum"}
    for s in concept.sections:
        if not s.lead.strip():
            findings.append(_finding(f"Abschnitt «{s.title}» hat keinen Leitsatz (lead).",
                                     "Ein bis zwei Sätze ergänzen, warum der Abschnitt wichtig ist."))
        if s.figure.type not in FIGURE_TYPES[s.kind]:
            allowed = ", ".join(sorted(FIGURE_TYPES[s.kind]))
            findings.append(_finding(
                f"Abschnitt «{s.title}» ({KIND_LABEL[s.kind]}) hat eine Abbildung vom Typ "
                f"«{s.figure.type}», die zu dieser Stufe nicht passt.",
                f"Für «{KIND_LABEL[s.kind]}» einen dieser Typen verwenden: {allowed}."))
        numbers = [i for i in s.figure.items if i.value is not None]
        if s.figure.type in ("pressure", "compare", "timeline") and len({i.unit.strip() for i in numbers}) > 1:
            units = ", ".join(sorted({i.unit.strip() or "ohne Einheit" for i in numbers}))
            findings.append(_finding(
                f"Die Abbildung in «{s.title}» stellt Werte mit verschiedenen Einheiten ({units}) auf eine Achse.",
                "Nur Werte mit derselben Einheit vergleichen (z. B. alle in Stunden oder alle in CHF); "
                "andere Zahlen in den Text oder in das Feld detail verschieben."))
        if len(s.figure.items) < 2:
            findings.append(_finding(f"Die Abbildung in «{s.title}» hat weniger als zwei Elemente.",
                                     "Die Abbildung mit den Elementen aus dem Abschnitt füllen.", "minor"))
        if s.kind == "wie" and s.serves not in why_ids:
            findings.append(_finding(
                f"Der Mechanismus «{s.title}» nennt kein Problem, das er löst (serves).",
                "In serves die id des Warum-Abschnitts angeben, den er löst, oder den fehlenden "
                "Warum-Abschnitt ergänzen. Ein Mechanismus ohne Problem gehört nach «Grenzen» oder weg."))
    return findings


def with_structure_findings(challenge: Challenge, concept: Concept) -> Challenge:
    """The challenger's verdict plus the code's structure findings."""
    extra = structure_findings(concept)
    if not extra:
        return challenge
    return challenge.model_copy(update={"findings": [*challenge.findings, *extra]})
