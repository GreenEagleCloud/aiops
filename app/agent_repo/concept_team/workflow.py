"""Concept team as an ADK dynamic workflow (hands-on slide 76).

    brief ─► researcher ─► concept_architect ─► challenger ──ACCEPT──► final document
                                  ▲                  │                 (HTML, PDF, Markdown)
                                  └─────REVISE───────┘   (at most CONCEPT_MAX_ROUNDS)

The architect returns a structured ``Concept``: a ladder Warum → Was → Wie →
Grenzen with one figure per section. The code checks the ladder (ladder.py),
draws the figures (figures.py) and builds the documents (document.py).

Rules live in this code (order of the roles, loop, round limit, acceptance
rule, saving the document); judgement lives in the LLM agents (research,
concept, critique). The agents are invoked with ctx.run_node(): the output of
one role is passed explicitly as input to the next one.
"""

from __future__ import annotations

from typing import Any, TypeVar

import structlog
from google.adk import Context, Event, Workflow
from google.adk.workflow import node
from google.genai import types
from pydantic import BaseModel, ValidationError

from app import config
from app.agent_repo.concept_team import document, ladder, render
from app.agent_repo.concept_team.agents import challenger, concept_architect, researcher
from app.agent_repo.concept_team.schemas import Challenge, Concept
from app.context.artifacts.artifact_tools import MARKDOWN_MIME, PDF_MIME
from app.handlers.activity import State, activity_metadata, update

logger = structlog.get_logger(__name__)

HTML_MIME = "text/html"
M = TypeVar("M", bound=BaseModel)

WORKFLOW_NAME = "concept_team"  # = agent id in the registry → label in the chat UI


# Display names of the roles in the work-in-progress panel of the chat UI.
ROLE_LABELS = {"researcher": "Researcher", "concept_architect": "Konzept-Architekt", "challenger": "Challenger"}


def _status(**roles: tuple[State, str]) -> list[dict[str, Any]]:
    """Status of the roles for the work-in-progress panel: role=(state, detail)."""
    return [update(role, state, detail, ROLE_LABELS[role]) for role, (state, detail) in roles.items()]


def _message(text: str, status: list[dict[str, Any]] | None = None, **output: Any) -> Event:
    """A chat message from the workflow itself (shown as 'Concept Team' in the UI).

    ``status`` announces which role works or waits; the UI shows it in its
    work-in-progress panel (see app/handlers/activity.py).
    """
    return Event(content=types.Content(role="model", parts=[types.Part(text=text)]),
                 output=output or None,
                 custom_metadata=activity_metadata(*status) if status else None)


def _validation_error(e: Exception) -> ValidationError | None:
    """The schema error behind an exception, if it is one.

    ADK validates output_schema inside the child node: invalid JSON arrives
    wrapped in a DynamicNodeFailError (original error in ``.error``).
    """
    cause = e if isinstance(e, ValidationError) else getattr(e, "error", None)
    return cause if isinstance(cause, ValidationError) else None


async def _structured(ctx: Context, agent: Any, schema: type[M], text: str, retry_hint: bool = False) -> M | None:
    """Run an agent with structured output; retry once if the output is invalid.

    With ``retry_hint`` the retry tells the agent what was wrong.
    """
    error = ""
    for attempt in (1, 2):
        node_input = text + (f"\n\nYOUR LAST ANSWER WAS INVALID, return the complete answer again. "
                             f"Errors:\n{error}" if error and retry_hint else "")
        try:
            return schema.model_validate(await ctx.run_node(agent, node_input))
        except Exception as e:  # noqa: BLE001 - re-raised below unless it is a ValidationError
            cause = _validation_error(e)
            if cause is None:
                raise
            error = "\n".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in cause.errors()[:5])
            logger.warning("Invalid structured output", agent=agent.name, attempt=attempt,
                           errors=cause.errors()[:2])
    return None


async def _challenge(ctx: Context, text: str) -> Challenge | None:
    """Run the challenger; retry once if its structured output is invalid."""
    return await _structured(ctx, challenger, Challenge, text)


async def _concept(ctx: Context, text: str) -> Concept | None:
    """Run the architect; normalize ids and ladder order of its concept."""
    concept = await _structured(ctx, concept_architect, Concept, text, retry_hint=True)
    return ladder.normalize(concept) if concept else None


async def _save_document(ctx: Context, brief: str, concept: Concept, rounds: list[Challenge],
                         dossier: str) -> list[str]:
    """Save the final concept as HTML, PDF and Markdown artifact (Artifacts panel)."""
    saved: list[str] = []
    title = render.concept_title(concept)
    stem = render.document_stem(title)
    for filename, data, mime in (
        (f"{stem}.html", lambda: document.concept_html(brief, concept, rounds, dossier).encode("utf-8"), HTML_MIME),
        (f"{stem}.pdf", lambda: document.concept_pdf(brief, concept, rounds, dossier), PDF_MIME),
        (f"{stem}.md", lambda: document.final_markdown(brief, concept, rounds, dossier).encode("utf-8"),
         MARKDOWN_MIME),
    ):
        try:
            await ctx.save_artifact(filename, types.Part(
                inline_data=types.Blob(mime_type=mime, data=data(), display_name=filename)))
            saved.append(filename)
        except Exception:  # noqa: BLE001 - the concept is still shown in the chat
            logger.warning("Saving concept artifact failed", filename=filename, exc_info=True)
    return saved


@node(name="concept_team_run", rerun_on_resume=True)
async def concept_team_run(ctx: Context, node_input: Any):
    brief = render.brief_from_content(node_input)
    if not brief:
        yield _message("Bitte gib ein Thema oder eine Fragestellung an, zu der das Team recherchieren "
                       "und ein Lösungskonzept ausarbeiten soll.")
        return
    if render.is_small_talk(brief):
        yield _message(render.INTRO)
        return
    max_rounds = config.CONCEPT_MAX_ROUNDS
    yield _message(f"🔎 Der Researcher recherchiert das Thema (Google Search, Webseiten, Wissensbasis). "
                   f"Danach schreibt der Konzept-Architekt das Lösungskonzept, und der Challenger prüft "
                   f"es in bis zu {max_rounds} Runde(n). Das dauert einige Minuten.",
                   _status(researcher=("working", "recherchiert das Thema"),
                           concept_architect=("waiting", "wartet auf das Recherche-Dossier"),
                           challenger=("waiting", "wartet auf das Konzept")))

    # ---------------------------------------------------- 1 research
    dossier: str = await ctx.run_node(researcher, render.research_input(brief))

    # ---------------------------------------------------- 2 concept ⇄ challenge
    yield _message("✍️ Der Konzept-Architekt baut das Lösungskonzept als Leiter Warum → Was → Wie → "
                   "Grenzen auf, mit einer einleitenden Grafik pro Abschnitt.",
                   _status(researcher=("done", "Dossier fertig"),
                           concept_architect=("working", "schreibt das Lösungskonzept")))
    concept = await _concept(ctx, render.architect_input(brief, dossier))
    if concept is None:
        yield _message("⚠️ Der Konzept-Architekt lieferte zweimal kein gültiges Konzept. Bitte starte den "
                       "Lauf noch einmal, eventuell mit einer präziseren Fragestellung.",
                       _status(concept_architect=("done", "kein gültiges Konzept"),
                               challenger=("done", "nicht gestartet")))
        return
    versions = 1
    yield _message(render.concept_md(concept, versions))
    rounds: list[Challenge] = []
    for round_no in range(1, max_rounds + 1):
        yield _message(f"🧐 Der Challenger prüft das Konzept (Runde {round_no} von {max_rounds}).",
                       _status(concept_architect=("waiting", f"Konzept v{versions} abgegeben, wartet auf die Challenge"),
                               challenger=("working", f"prüft das Konzept (Runde {round_no} von {max_rounds})")))
        previous = rounds[-1] if rounds else None
        challenge = await _challenge(ctx, render.challenger_input(brief, dossier, concept, round_no, previous))
        if challenge is None:
            break
        # The ladder rules are checked in code; violations count like the challenger's findings.
        challenge = ladder.with_structure_findings(challenge, concept)
        rounds.append(challenge)
        revise = not challenge.accepted() and round_no < max_rounds
        verdict = f"Runde {round_no}: Score {challenge.score}/10, " + (
            "akzeptiert" if challenge.accepted() else f"{len(challenge.blocking())} Blocker/Major")
        yield _message(render.challenge_md(challenge, round_no, max_rounds),
                       _status(concept_architect=("working", f"überarbeitet das Konzept (v{versions + 1})"),
                               challenger=("waiting", verdict)) if revise
                       else _status(challenger=("done", verdict)))
        logger.info("Concept challenged", round=round_no, verdict=challenge.verdict, score=challenge.score,
                    blocking=len(challenge.blocking()), accepted=challenge.accepted())
        if not revise:
            break
        revised = await _concept(ctx, render.architect_input(brief, dossier, concept, challenge))
        if revised is None:  # keep the last valid version
            logger.warning("Revision invalid, keeping the previous concept", version=versions)
            yield _message(f"⚠️ Die Überarbeitung war ungültig; das Team schliesst mit Konzept v{versions} ab.")
            break
        concept = revised
        versions += 1
        yield _message(render.concept_md(concept, versions))

    # ---------------------------------------------------- 3 final document
    title = render.concept_title(concept)
    files = await _save_document(ctx, brief, concept, rounds, dossier)
    ctx.state["concept_team:last_title"] = title
    last = rounds[-1] if rounds else None
    yield _message(
        render.final_message(rounds, max_rounds, files),
        _status(researcher=("done", "Dossier fertig"),
                concept_architect=("done", f"Konzept fertig ({versions} Fassung(en))"),
                challenger=("done", f"{len(rounds)} Runde(n)" if rounds else "kein gültiges Urteil")),
        title=title,
        accepted=bool(last and last.accepted()),
        rounds=len(rounds),
        score=last.score if last else None,
        files=files,
    )


concept_team = Workflow(name=WORKFLOW_NAME, edges=[("START", concept_team_run)])
