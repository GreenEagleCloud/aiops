"""Hand-off texts for the agents and Markdown for the chat and the final document.

Pure functions (no ADK, no I/O), tested in tests/test_concept_team.py.
"""

from __future__ import annotations

import json
import re

from google.genai import types

from app.agent_repo.concept_team.schemas import Challenge, Finding
from app.context.artifacts.artifact_tools import safe_filename

_SEVERITY_LABEL = {"blocker": "BLOCKER", "major": "MAJOR", "minor": "minor"}

INTRO = """\
👋 Wir sind das **Concept Team**: drei Agenten, die zu deinem Thema ein Lösungskonzept erarbeiten.

1. 🔎 **Researcher**: recherchiert mit Google Search, Webseiten und der Kurs-Wissensbasis und \
erstellt ein Dossier mit Quellen.
2. ✍️ **Konzept-Architekt**: arbeitet daraus ein Lösungskonzept aus (Optionen, Zielbild, \
Umsetzungsplan, Risiken, KPIs).
3. 🧐 **Challenger**: prüft das Konzept kritisch. Bei Blocker- oder Major-Befunden wird es überarbeitet.

Gib ein Thema oder eine Fragestellung ein, zum Beispiel: *«Wie kann eine Treuhandfirma mit \
20 Mitarbeitenden KI-Agenten für die Belegverarbeitung einsetzen?»* Je mehr Kontext du \
mitgibst (Organisation, Budget, Rahmenbedingungen), desto besser wird das Konzept. Ein Lauf \
dauert einige Minuten; das Ergebnis liegt danach als Markdown und PDF im Artifacts-Panel."""

# Greetings and "who are you" questions get the intro instead of a full team run.
# A greeting followed by a real topic ("Hallo, wie kann ...?") is still a topic.
_GREETING_ONLY = re.compile(
    r"\W*(hallo|hello|hi|hey|hoi|sali|grüezi|grüss gott|guten (morgen|tag|abend)|servus|moin|help|hilfe)"
    r"\W*(\w+\W*){0,2}",
    flags=re.IGNORECASE,
)
_INTRO_QUESTION = re.compile(
    r"introduce yourself|stell (dich|euch) vor|wer (bist du|seid ihr)|"
    r"was (kannst du|könnt ihr|machst du|macht ihr)\W*$|who are you|what can you do",
    flags=re.IGNORECASE,
)


def is_small_talk(brief: str) -> bool:
    """True for a greeting or 'who are you' question without an actual topic."""
    text = brief.strip()
    if len(text.split()) > 8:
        return False
    return bool(_GREETING_ONLY.fullmatch(text) or _INTRO_QUESTION.search(text))


# ── Input from the chat ──────────────────────────────────────────────────────

def brief_from_content(content: types.Content | str | None) -> str:
    """The user's brief: all text parts (uploaded text files arrive as text parts)."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content.strip()
    return "\n\n".join(p.text.strip() for p in content.parts or [] if p.text and p.text.strip())


# ── Hand-offs to the agents ──────────────────────────────────────────────────

def research_input(brief: str) -> str:
    return f"BRIEF:\n{brief}"


def architect_input(brief: str, dossier: str, previous: str | None = None,
                    challenge: Challenge | None = None) -> str:
    text = f"BRIEF:\n{brief}\n\nRESEARCH DOSSIER:\n{dossier}"
    if previous is not None and challenge is not None:
        text += (f"\n\nYOUR PREVIOUS CONCEPT:\n{previous}"
                 f"\n\nCHALLENGE (revise the concept accordingly):\n{challenge_json(challenge)}")
    return text


def challenger_input(brief: str, dossier: str, concept: str, round_no: int,
                     previous: Challenge | None = None) -> str:
    text = f"ROUND: {round_no}\n\nBRIEF:\n{brief}\n\nRESEARCH DOSSIER:\n{dossier}\n\nCONCEPT:\n{concept}"
    if previous is not None:
        text += f"\n\nYOUR FINDINGS OF THE PREVIOUS ROUND:\n{challenge_json(previous)}"
    return text


def challenge_json(challenge: Challenge) -> str:
    return json.dumps(challenge.model_dump(), ensure_ascii=False, indent=2)


# ── Chat messages ────────────────────────────────────────────────────────────

def _finding_md(f: Finding) -> str:
    return f"- **{_SEVERITY_LABEL[f.severity]}** · {f.area}: {f.issue}\n  *Empfehlung:* {f.recommendation}"


def challenge_md(ch: Challenge, round_no: int, max_rounds: int) -> str:
    accepted = ch.accepted()
    status = "✅ akzeptiert" if accepted else "🔁 Überarbeitung nötig"
    blocking = len(ch.blocking())
    minor = len(ch.findings) - blocking
    lines = [f"### Challenge – Runde {round_no} von {max_rounds}: {status}",
             f"**Score:** {ch.score}/10 · {blocking} Blocker/Major · {minor} Minor", "", ch.summary]
    if ch.resolved:
        lines += ["", "**Erledigt seit der letzten Runde**", *[f"- {r}" for r in ch.resolved]]
    if ch.strengths:
        lines += ["", "**Stärken**", *[f"- {s}" for s in ch.strengths]]
    if ch.findings:
        lines += ["", "**Befunde**", *[_finding_md(f) for f in ch.findings]]
    if ch.verdict == "ACCEPT" and not accepted:
        lines += ["", "_Der Challenger hat akzeptiert, es sind aber noch Blocker/Major-Befunde offen; "
                      "die Regel im Workflow verlangt eine Überarbeitung._"]
    if not accepted:
        lines += ["", "→ Der Konzept-Architekt überarbeitet das Konzept." if round_no < max_rounds
                  else "→ Rundenlimit erreicht: Das Konzept wird mit offenen Befunden abgeschlossen."]
    return "\n".join(lines)


# ── Final document ───────────────────────────────────────────────────────────

def concept_title(concept: str) -> str:
    m = re.search(r"^#\s+(.+)$", concept, flags=re.MULTILINE)
    return m.group(1).strip() if m else "Lösungskonzept"


def document_stem(title: str) -> str:
    """Short file name from the concept title: main title only, 'Konzept' once, ≤ 60 chars."""
    main = re.split(r"\s*[:–—|]\s*", title, maxsplit=1)[0] or title
    if "konzept" not in main.lower() and "concept" not in main.lower():
        main = f"Konzept {main}"
    if len(main) > 60:
        main = main[:60].rsplit(" ", 1)[0]
    return safe_filename(main, "")


def final_document(brief: str, concept: str, rounds: list[Challenge], dossier: str) -> str:
    """Concept + challenge log + research dossier as one Markdown document."""
    log = ["## Challenge-Protokoll", "",
           "| Runde | Urteil | Score | Blocker/Major | Minor |", "|---|---|---|---|---|"]
    for i, ch in enumerate(rounds, 1):
        blocking = len(ch.blocking())
        verdict = "akzeptiert" if ch.accepted() else "überarbeiten"
        log.append(f"| {i} | {verdict} | {ch.score}/10 | {blocking} | {len(ch.findings) - blocking} |")
    if rounds and rounds[-1].findings:
        log += ["", "**Offene Befunde der letzten Runde**", *[_finding_md(f) for f in rounds[-1].findings]]
    return "\n\n".join([
        concept.strip(),
        "---",
        "\n".join(log),
        "---",
        f"## Anhang: Auftrag\n\n{brief}",
        f"## Anhang: Recherche-Dossier\n\n{dossier.strip()}",
        "_Erstellt vom Concept Team (Researcher → Konzept-Architekt ⇄ Challenger)._",
    ])


def final_message(rounds: list[Challenge], max_rounds: int, files: list[str]) -> str:
    last = rounds[-1] if rounds else None
    if last is None:
        head = "⚠️ Das Konzept konnte nicht geprüft werden (der Challenger lieferte kein gültiges Urteil)."
    elif last.accepted():
        head = f"✅ Konzept nach {len(rounds)} Runde(n) akzeptiert (Score {last.score}/10)."
    else:
        head = (f"⚠️ Rundenlimit ({max_rounds}) erreicht. Das Konzept hat noch "
                f"{len(last.blocking())} offene Blocker/Major-Befunde (Score {last.score}/10).")
    if files:
        head += "\n\nGespeichert im Artifacts-Panel: " + ", ".join(f"`{f}`" for f in files)
    return head
