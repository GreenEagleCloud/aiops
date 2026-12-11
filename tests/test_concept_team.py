"""Concept team: acceptance rule, rendering and the workflow loop (offline, fake agents)."""

from __future__ import annotations

from typing import Any

import pytest
from google.adk.apps.app import App
from google.adk.artifacts import InMemoryArtifactService
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.workflow import node
from google.genai import types

from app.agent_repo.concept_team import render, workflow
from app.agent_repo.concept_team.schemas import Challenge, Finding

CONCEPT_V1 = "# KI-Helpdesk\n\n## Management summary\nVersion 1"
CONCEPT_V2 = "# KI-Helpdesk\n\n## Management summary\nVersion 2"
DOSSIER = "## Recherche-Dossier: Helpdesk\n- Fakt [1]\n\n### Quellen\n[1] https://example.org"


def _challenge(verdict: str, *severities: str, score: int = 6) -> Challenge:
    return Challenge(
        verdict=verdict, score=score, summary="Urteil.", strengths=["klar"],
        findings=[Finding(severity=s, area="Kosten", issue=f"Problem {i}", recommendation="beheben")
                  for i, s in enumerate(severities)],
    )


# ── Acceptance rule ──────────────────────────────────────────────────────────

def test_accept_without_blocking_findings():
    assert _challenge("ACCEPT", "minor").accepted()


def test_accept_with_major_finding_is_overruled_by_code():
    ch = _challenge("ACCEPT", "major")
    assert not ch.accepted()
    assert "Regel im Workflow" in render.challenge_md(ch, 1, 3)


def test_revise_is_never_accepted():
    assert not _challenge("REVISE").accepted()


# ── Rendering ────────────────────────────────────────────────────────────────

def test_brief_from_content_joins_text_parts():
    content = types.Content(role="user", parts=[types.Part(text="[File: a.txt]\nKontext"),
                                                types.Part(text="  Thema X  ")])
    assert render.brief_from_content(content) == "[File: a.txt]\nKontext\n\nThema X"
    assert render.brief_from_content(None) == ""


def test_architect_input_contains_challenge_only_in_revision():
    first = render.architect_input("Thema", DOSSIER)
    assert "CHALLENGE" not in first and "RESEARCH DOSSIER" in first
    rev = render.architect_input("Thema", DOSSIER, CONCEPT_V1, _challenge("REVISE", "major"))
    assert "YOUR PREVIOUS CONCEPT" in rev and "Problem 0" in rev


def test_challenge_md_announces_next_step():
    assert "überarbeitet" in render.challenge_md(_challenge("REVISE", "major"), 1, 3)
    assert "Rundenlimit" in render.challenge_md(_challenge("REVISE", "major"), 3, 3)
    assert "✅ akzeptiert" in render.challenge_md(_challenge("ACCEPT"), 2, 3)


def test_final_document_has_concept_log_and_dossier():
    doc = render.final_document("Thema", CONCEPT_V2, [_challenge("REVISE", "major"), _challenge("ACCEPT", "minor")],
                                DOSSIER)
    assert doc.startswith("# KI-Helpdesk")
    assert "## Challenge-Protokoll" in doc and "| 2 | akzeptiert |" in doc
    assert "Recherche-Dossier" in doc and "https://example.org" in doc
    assert render.concept_title(doc) == "KI-Helpdesk"


def test_document_stem_is_short_and_says_konzept_once():
    assert render.document_stem("KI-Helpdesk") == "Konzept_KI-Helpdesk"
    stem = render.document_stem("KI-Agenten in der Belegverarbeitung: Konzept für eine Schweizer KMU-Treuhandfirma")
    assert stem == "Konzept_KI-Agenten_in_der_Belegverarbeitung"
    assert render.document_stem("Lösungskonzept Helpdesk") == "Lösungskonzept_Helpdesk"
    assert len(render.document_stem("Sehr " * 30)) <= 68


# ── Workflow loop with fake agents ───────────────────────────────────────────

def _fake_team(monkeypatch, verdicts: list[Challenge | dict]) -> dict[str, list[Any]]:
    """Replace the three LLM agents by function nodes that record their input."""
    calls: dict[str, list[Any]] = {"researcher": [], "concept_architect": [], "challenger": []}

    @node(name="researcher")
    def fake_researcher(node_input: str) -> str:
        calls["researcher"].append(node_input)
        return DOSSIER

    @node(name="concept_architect")
    def fake_architect(node_input: str) -> str:
        calls["concept_architect"].append(node_input)
        return CONCEPT_V1 if len(calls["concept_architect"]) == 1 else CONCEPT_V2

    @node(name="challenger")
    def fake_challenger(node_input: str) -> dict:
        calls["challenger"].append(node_input)
        v = verdicts[min(len(calls["challenger"]), len(verdicts)) - 1]
        return v.model_dump() if isinstance(v, Challenge) else v

    monkeypatch.setattr(workflow, "researcher", fake_researcher)
    monkeypatch.setattr(workflow, "concept_architect", fake_architect)
    monkeypatch.setattr(workflow, "challenger", fake_challenger)
    return calls


async def _run(text: str, max_rounds: int, monkeypatch) -> tuple[list[str], dict | None, list[str]]:
    monkeypatch.setattr(workflow.config, "CONCEPT_MAX_ROUNDS", max_rounds)
    app = App(name="concept_test", root_agent=workflow.Workflow(
        name=workflow.WORKFLOW_NAME, edges=[("START", workflow.concept_team_run)]))
    sessions, artifacts = InMemorySessionService(), InMemoryArtifactService()
    session = await sessions.create_session(app_name=app.name, user_id="u")
    runner = Runner(app=app, session_service=sessions, artifact_service=artifacts)
    messages, result = [], None
    async for ev in runner.run_async(user_id="u", session_id=session.id,
                                     new_message=types.Content(role="user", parts=[types.Part(text=text)])):
        if ev.author == workflow.WORKFLOW_NAME and ev.content and ev.content.parts:
            messages.append("".join(p.text or "" for p in ev.content.parts))
            if isinstance(ev.output, dict):
                result = ev.output
    files = await artifacts.list_artifact_keys(app_name=app.name, user_id="u", session_id=session.id)
    return messages, result, files


@pytest.mark.asyncio
async def test_revise_then_accept(monkeypatch):
    calls = _fake_team(monkeypatch, [_challenge("REVISE", "major"), _challenge("ACCEPT", "minor", score=8)])
    messages, result, files = await _run("KI-Helpdesk für die IT", 3, monkeypatch)

    assert len(calls["researcher"]) == 1 and "KI-Helpdesk für die IT" in calls["researcher"][0]
    assert len(calls["concept_architect"]) == 2          # draft + one revision
    assert "Problem 0" in calls["concept_architect"][1]  # revision sees the finding
    assert len(calls["challenger"]) == 2
    assert "Version 2" in calls["challenger"][1]        # round 2 reviews the revision
    assert result["accepted"] is True and result["rounds"] == 2 and result["score"] == 8
    assert sorted(files) == ["Konzept_KI-Helpdesk.md", "Konzept_KI-Helpdesk.pdf"]
    challenges = [m for m in messages if m.startswith("### Challenge")]
    assert "Runde 1 von 3" in challenges[0] and "Runde 2 von 3" in challenges[1]
    assert messages[0].startswith("🔎")  # progress message before the research


@pytest.mark.asyncio
async def test_round_limit_stops_the_loop(monkeypatch):
    calls = _fake_team(monkeypatch, [_challenge("REVISE", "blocker")])
    messages, result, _ = await _run("Thema", 2, monkeypatch)

    assert len(calls["challenger"]) == 2 and len(calls["concept_architect"]) == 2
    assert result["accepted"] is False and result["rounds"] == 2
    assert "Rundenlimit" in messages[-1]


@pytest.mark.asyncio
async def test_invalid_challenger_output_is_retried_once(monkeypatch):
    calls = _fake_team(monkeypatch, [{"verdict": "MAYBE"}])
    messages, result, files = await _run("Thema", 3, monkeypatch)

    assert len(calls["challenger"]) == 2  # first try + one retry
    assert result["rounds"] == 0 and result["accepted"] is False
    assert "kein gültiges Urteil" in messages[-1]
    assert len(files) == 2  # the unreviewed concept is still saved


@pytest.mark.asyncio
async def test_schema_error_inside_the_challenger_node_is_retried(monkeypatch):
    # A real LlmAgent validates output_schema inside the node: the error reaches
    # the workflow wrapped by ctx.run_node, it must not abort the whole run.
    calls = _fake_team(monkeypatch, [_challenge("ACCEPT")])
    attempts: list[str] = []

    @node(name="challenger")
    def invalid_challenger(node_input: str) -> dict:
        attempts.append(node_input)
        return Challenge.model_validate_json('{"verdict": "ACCEPT", "score": 11, "summary": "x"}').model_dump()

    monkeypatch.setattr(workflow, "challenger", invalid_challenger)
    messages, result, files = await _run("Thema", 3, monkeypatch)

    assert len(attempts) == 2 and len(calls["concept_architect"]) == 1
    assert result["rounds"] == 0 and "kein gültiges Urteil" in messages[-1]
    assert len(files) == 2


@pytest.mark.asyncio
async def test_other_challenger_errors_are_not_swallowed(monkeypatch):
    _fake_team(monkeypatch, [_challenge("ACCEPT")])

    @node(name="challenger")
    def broken_challenger(node_input: str) -> dict:
        raise RuntimeError("quota exhausted")

    monkeypatch.setattr(workflow, "challenger", broken_challenger)
    with pytest.raises(Exception, match="quota exhausted"):
        await _run("Thema", 3, monkeypatch)


@pytest.mark.asyncio
async def test_empty_brief_asks_for_a_topic(monkeypatch):
    calls = _fake_team(monkeypatch, [_challenge("ACCEPT")])
    messages, result, _ = await _run("   ", 3, monkeypatch)

    assert not calls["researcher"]
    assert "Thema" in messages[0] and result is None


# ── Small talk / agent switch ────────────────────────────────────────────────

@pytest.mark.parametrize("text", ["Hallo", "Hello!", "Hello! Please introduce yourself briefly.", "hi there",
                                  "Grüezi mitenand", "Wer seid ihr?", "Was könnt ihr?", "Hilfe"])
def test_small_talk_is_detected(text):
    assert render.is_small_talk(text)


@pytest.mark.parametrize("text", ["Hallo, wie kann eine Schule KI-Agenten einsetzen?",
                                  "Konzept für E-Bike-Sharing", "Hilfe bei Datenschutz im Spital",
                                  "KI-Helpdesk für die IT einer Gemeinde mit 50 Mitarbeitenden"])
def test_topics_are_not_small_talk(text):
    assert not render.is_small_talk(text)


@pytest.mark.asyncio
async def test_greeting_gets_intro_without_team_run(monkeypatch):
    calls = _fake_team(monkeypatch, [_challenge("ACCEPT")])
    messages, result, files = await _run("Hello! Please introduce yourself briefly.", 3, monkeypatch)

    assert not calls["researcher"] and not files
    assert messages == [render.INTRO]


def test_registry_exposes_intro_for_the_ui():
    from app.agent_repo.agent_registry import list_agents
    meta = next(a for a in list_agents() if a["id"] == "concept_team")
    assert meta["intro"] == render.INTRO and meta["has_artifacts"] is True
    assert all("intro" not in a for a in list_agents() if a["id"] != "concept_team")
