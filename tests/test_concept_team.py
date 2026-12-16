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

from app.agent_repo.concept_team import document, render, workflow
from app.agent_repo.concept_team.schemas import Challenge, Finding
from app.handlers.activity import activity_updates
from tests.concept_sample import sample_concept, sample_concept_dict

FILES = ["Konzept_KI-Helpdesk.html", "Konzept_KI-Helpdesk.md", "Konzept_KI-Helpdesk.pdf"]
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
    rev = render.architect_input("Thema", DOSSIER, sample_concept(), _challenge("REVISE", "major"))
    assert "YOUR PREVIOUS CONCEPT (JSON)" in rev and "Problem 0" in rev and '"warum-last"' in rev


def test_challenger_sees_the_concept_with_figures_as_text():
    text = render.challenger_input("Thema", DOSSIER, sample_concept(), 1)
    assert "## Warum · Das IT-Team erstickt in Standardanfragen" in text
    assert "Abbildung 1: Heute und mit dem Helpdesk" in text and "Antwortzeit: bis 2 Tage → Sekunden" in text
    assert "<svg" not in text


def test_challenge_md_announces_next_step():
    assert "überarbeitet" in render.challenge_md(_challenge("REVISE", "major"), 1, 3)
    assert "Rundenlimit" in render.challenge_md(_challenge("REVISE", "major"), 3, 3)
    assert "✅ akzeptiert" in render.challenge_md(_challenge("ACCEPT"), 2, 3)


def test_final_document_has_concept_log_and_dossier():
    doc = document.final_markdown("Thema", sample_concept(2),
                                  [_challenge("REVISE", "major"), _challenge("ACCEPT", "minor")], DOSSIER)
    assert doc.startswith("# KI-Helpdesk")
    assert "## Challenge-Protokoll" in doc and "| 2 | akzeptiert |" in doc
    assert "Recherche-Dossier" in doc and "https://example.org" in doc
    assert "## Revisionsnotizen" in doc
    assert render.concept_title(sample_concept()) == "KI-Helpdesk"


def test_concept_message_for_the_chat_shows_the_ladder_with_figures():
    md = render.concept_md(sample_concept(), 2)
    assert md.startswith("### ✍️ Konzept v2: KI-Helpdesk")
    assert "*Aufbau: Warum → Was → Wie → Grenzen*" in md
    assert md.count("<svg") == 10  # spine + one figure per section
    # Each SVG is on one line between blank lines: a Markdown HTML block must not contain a blank line.
    for block in md.split("\n\n"):
        if "<svg" in block:
            assert "\n" not in block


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
    def fake_architect(node_input: str) -> dict:
        calls["concept_architect"].append(node_input)
        return sample_concept_dict(len(calls["concept_architect"]))

    @node(name="challenger")
    def fake_challenger(node_input: str) -> dict:
        calls["challenger"].append(node_input)
        v = verdicts[min(len(calls["challenger"]), len(verdicts)) - 1]
        return v.model_dump() if isinstance(v, Challenge) else v

    monkeypatch.setattr(workflow, "researcher", fake_researcher)
    monkeypatch.setattr(workflow, "concept_architect", fake_architect)
    monkeypatch.setattr(workflow, "challenger", fake_challenger)
    return calls


async def _run(text: str, max_rounds: int, monkeypatch,
               activity: list[dict] | None = None) -> tuple[list[str], dict | None, list[str]]:
    monkeypatch.setattr(workflow.config, "CONCEPT_MAX_ROUNDS", max_rounds)
    app = App(name="concept_test", root_agent=workflow.Workflow(
        name=workflow.WORKFLOW_NAME, edges=[("START", workflow.concept_team_run)]))
    sessions, artifacts = InMemorySessionService(), InMemoryArtifactService()
    session = await sessions.create_session(app_name=app.name, user_id="u")
    runner = Runner(app=app, session_service=sessions, artifact_service=artifacts)
    messages, result = [], None
    async for ev in runner.run_async(user_id="u", session_id=session.id,
                                     new_message=types.Content(role="user", parts=[types.Part(text=text)])):
        if activity is not None:
            activity.extend(activity_updates(ev, workflow.WORKFLOW_NAME))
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
    assert sorted(files) == FILES
    concepts = [m for m in messages if m.startswith("### ✍️ Konzept")]
    assert [c.split(":")[0] for c in concepts] == ["### ✍️ Konzept v1", "### ✍️ Konzept v2"]
    challenges = [m for m in messages if m.startswith("### Challenge")]
    assert "Runde 1 von 3" in challenges[0] and "Runde 2 von 3" in challenges[1]
    assert messages[0].startswith("🔎")  # progress message before the research


@pytest.mark.asyncio
async def test_workflow_reports_the_activity_of_its_roles(monkeypatch):
    _fake_team(monkeypatch, [_challenge("REVISE", "major"), _challenge("ACCEPT", score=8)])
    activity: list[dict] = []
    await _run("KI-Helpdesk", 3, monkeypatch, activity)

    # The explicit status survives the ADK runner (custom_metadata on the workflow's messages).
    assert activity[:3] == [
        {"agent": "researcher", "state": "working", "detail": "recherchiert das Thema", "label": "Researcher"},
        {"agent": "concept_architect", "state": "waiting", "detail": "wartet auf das Recherche-Dossier",
         "label": "Konzept-Architekt"},
        {"agent": "challenger", "state": "waiting", "detail": "wartet auf das Konzept", "label": "Challenger"},
    ]
    details = [(u["agent"], u["state"], u["detail"]) for u in activity]
    assert ("concept_architect", "working", "überarbeitet das Konzept (v2)") in details
    assert ("challenger", "working", "prüft das Konzept (Runde 2 von 3)") in details
    final = {u["agent"]: u for u in activity}  # last update per role
    assert all(u["state"] == "done" for u in final.values())
    assert final["concept_architect"]["detail"] == "Konzept fertig (2 Fassung(en))"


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
    assert sorted(files) == FILES  # the unreviewed concept is still saved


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
    assert len(files) == 3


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
async def test_invalid_concept_is_retried_with_the_errors(monkeypatch):
    calls = _fake_team(monkeypatch, [_challenge("ACCEPT", score=8)])
    inputs: list[str] = []

    @node(name="concept_architect")
    def flaky_architect(node_input: str) -> dict:
        inputs.append(node_input)
        if len(inputs) == 1:  # like ADK: the schema error is raised inside the node
            workflow.Concept.model_validate({"title": "x"})
        return sample_concept_dict()

    monkeypatch.setattr(workflow, "concept_architect", flaky_architect)
    messages, result, files = await _run("Thema", 3, monkeypatch)

    assert len(inputs) == 2 and "YOUR LAST ANSWER WAS INVALID" in inputs[1] and "one_liner" in inputs[1]
    assert result["accepted"] is True and sorted(files) == FILES
    assert len(calls["challenger"]) == 1


@pytest.mark.asyncio
async def test_no_valid_concept_ends_the_run_without_challenge(monkeypatch):
    calls = _fake_team(monkeypatch, [_challenge("ACCEPT")])

    @node(name="concept_architect")
    def broken_architect(node_input: str) -> dict:
        return {"title": "nur ein Titel"}

    monkeypatch.setattr(workflow, "concept_architect", broken_architect)
    messages, result, files = await _run("Thema", 3, monkeypatch)

    assert not calls["challenger"] and not files and result is None
    assert "kein gültiges Konzept" in messages[-1]


@pytest.mark.asyncio
async def test_structure_findings_of_the_code_force_a_revision(monkeypatch):
    # The challenger accepts, but the first draft has no Grenzen level and a Wie without serves.
    calls = _fake_team(monkeypatch, [_challenge("ACCEPT", score=9)])
    drafts: list[str] = []

    @node(name="concept_architect")
    def architect(node_input: str) -> dict:
        drafts.append(node_input)
        concept = sample_concept_dict(len(drafts))
        if len(drafts) == 1:
            concept["sections"] = [s for s in concept["sections"] if s["kind"] != "grenzen"]
            concept["sections"][3]["serves"] = ""
        return concept

    monkeypatch.setattr(workflow, "concept_architect", architect)
    messages, result, _ = await _run("Thema", 3, monkeypatch)

    first = next(m for m in messages if m.startswith("### Challenge"))
    assert "Struktur (Code-Prüfung)" in first and "«Grenzen» fehlt" in first and "serves" in first
    assert len(drafts) == 2 and "Struktur (Code-Prüfung)" in drafts[1]  # the architect sees the findings
    assert result["accepted"] is True and result["rounds"] == 2


@pytest.mark.asyncio
async def test_invalid_revision_keeps_the_last_valid_concept(monkeypatch):
    _fake_team(monkeypatch, [_challenge("REVISE", "major")])
    drafts: list[str] = []

    @node(name="concept_architect")
    def architect(node_input: str) -> dict:
        drafts.append(node_input)
        return sample_concept_dict() if len(drafts) == 1 else {"title": "kaputt"}

    monkeypatch.setattr(workflow, "concept_architect", architect)
    messages, result, files = await _run("Thema", 3, monkeypatch)

    assert len(drafts) == 3  # draft + revision + retry of the revision
    assert any("schliesst mit Konzept v1 ab" in m for m in messages)
    assert result["rounds"] == 1 and result["accepted"] is False and sorted(files) == FILES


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
