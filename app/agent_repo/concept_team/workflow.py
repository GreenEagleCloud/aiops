"""Concept team as an ADK dynamic workflow (hands-on slide 76).

    brief ─► researcher ─► concept_architect ─► challenger ──ACCEPT──► final document
                                  ▲                  │
                                  └─────REVISE───────┘   (at most CONCEPT_MAX_ROUNDS)

Rules live in this code (order of the roles, loop, round limit, acceptance
rule, saving the document); judgement lives in the LLM agents (research,
concept, critique). The agents are invoked with ctx.run_node(): the output of
one role is passed explicitly as input to the next one.
"""

from __future__ import annotations

from typing import Any

import structlog
from google.adk import Context, Event, Workflow
from google.adk.workflow import node
from google.genai import types
from pydantic import ValidationError

from app import config
from app.agent_repo.concept_team import render
from app.agent_repo.concept_team.agents import challenger, concept_architect, researcher
from app.agent_repo.concept_team.schemas import Challenge
from app.context.artifacts.artifact_tools import MARKDOWN_MIME, PDF_MIME, markdown_to_pdf

logger = structlog.get_logger(__name__)

WORKFLOW_NAME = "concept_team"  # = agent id in the registry → label in the chat UI


def _message(text: str, **output: Any) -> Event:
    """A chat message from the workflow itself (shown as 'Concept Team' in the UI)."""
    return Event(content=types.Content(role="model", parts=[types.Part(text=text)]),
                 output=output or None)


async def _challenge(ctx: Context, text: str) -> Challenge | None:
    """Run the challenger; retry once if its structured output is invalid."""
    for attempt in (1, 2):
        try:
            return Challenge.model_validate(await ctx.run_node(challenger, text))
        except Exception as e:  # noqa: BLE001 - re-raised below unless it is a ValidationError
            # ADK validates output_schema inside the child node: invalid JSON arrives
            # wrapped in a DynamicNodeFailError (original error in `.error`).
            cause = e if isinstance(e, ValidationError) else getattr(e, "error", None)
            if not isinstance(cause, ValidationError):
                raise
            logger.warning("Invalid challenger output", attempt=attempt, errors=cause.errors()[:2])
    return None


async def _save_document(ctx: Context, title: str, markdown: str) -> list[str]:
    """Save the final concept as Markdown and PDF artifact (Artifacts panel)."""
    saved: list[str] = []
    stem = render.document_stem(title)
    for filename, data, mime in (
        (f"{stem}.md", lambda: markdown.encode("utf-8"), MARKDOWN_MIME),
        (f"{stem}.pdf", lambda: markdown_to_pdf(markdown, title), PDF_MIME),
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
                   f"es in bis zu {max_rounds} Runde(n). Das dauert einige Minuten.")

    # ---------------------------------------------------- 1 research
    dossier: str = await ctx.run_node(researcher, render.research_input(brief))

    # ---------------------------------------------------- 2 concept ⇄ challenge
    yield _message("✍️ Der Konzept-Architekt arbeitet das Lösungskonzept aus.")
    concept: str = await ctx.run_node(concept_architect, render.architect_input(brief, dossier))
    rounds: list[Challenge] = []
    for round_no in range(1, max_rounds + 1):
        yield _message(f"🧐 Der Challenger prüft das Konzept (Runde {round_no} von {max_rounds}).")
        previous = rounds[-1] if rounds else None
        challenge = await _challenge(ctx, render.challenger_input(brief, dossier, concept, round_no, previous))
        if challenge is None:
            break
        rounds.append(challenge)
        yield _message(render.challenge_md(challenge, round_no, max_rounds))
        logger.info("Concept challenged", round=round_no, verdict=challenge.verdict, score=challenge.score,
                    blocking=len(challenge.blocking()), accepted=challenge.accepted())
        if challenge.accepted() or round_no == max_rounds:
            break
        concept = await ctx.run_node(
            concept_architect, render.architect_input(brief, dossier, concept, challenge))

    # ---------------------------------------------------- 3 final document
    title = render.concept_title(concept)
    document = render.final_document(brief, concept, rounds, dossier)
    files = await _save_document(ctx, title, document)
    ctx.state["concept_team:last_title"] = title
    last = rounds[-1] if rounds else None
    yield _message(
        render.final_message(rounds, max_rounds, files),
        title=title,
        accepted=bool(last and last.accepted()),
        rounds=len(rounds),
        score=last.score if last else None,
        files=files,
    )


concept_team = Workflow(name=WORKFLOW_NAME, edges=[("START", concept_team_run)])
