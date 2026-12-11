"""Agent-Evaluation des Summarizers mit dem ADK-Eval-Framework (Hands-on Folie 185ff).

Eval Set und Kriterien liegen in evals/summarizer_agent/ (auch für ``adk web evals``):

- summarizer_basis.evalset.json  Eval Set mit vier Eval Cases
- test_config.json               Kriterien: Tool-Trajektorie, Antwort gegen Referenz
                                 (LLM-as-a-Judge), Rubriken

Zwei Arten von Tests:

- Offline (immer): Die Dateien passen zum ADK-Schema, die erwarteten Tools gibt es
  im Agenten, und die Trajektorien-Prüfung verhält sich wie konfiguriert. Kein LLM.
- Live (``-m agent_eval``, nur mit RUN_AGENT_EVALS=1): führt den Agenten und das
  Judge-Modell wirklich aus (Gemini, ~2–4 Minuten, kostet Tokens):

      RUN_AGENT_EVALS=1 uv run pytest -m agent_eval --no-cov
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from google.adk.evaluation.eval_case import IntermediateData, Invocation
from google.adk.evaluation.eval_config import EvalConfig
from google.adk.evaluation.eval_metrics import EvalMetric, EvalStatus
from google.adk.evaluation.eval_set import EvalSet
from google.adk.evaluation.trajectory_evaluator import TrajectoryEvaluator
from google.genai import types

from app.agent_repo.summarizer_agent.agent import summarizer_agent

EVAL_DIR = Path(__file__).resolve().parent.parent / "evals" / "summarizer_agent"
EVAL_SET = EVAL_DIR / "summarizer_basis.evalset.json"
CONFIG = EVAL_DIR / "test_config.json"


def _eval_set() -> EvalSet:
    return EvalSet.model_validate_json(EVAL_SET.read_text(encoding="utf-8"))


def _config() -> EvalConfig:
    return EvalConfig.model_validate_json(CONFIG.read_text(encoding="utf-8"))


def _tool_name(tool) -> str:
    return getattr(tool, "name", None) or getattr(tool, "__name__", type(tool).__name__)


# ── Offline: Schema und Konsistenz ───────────────────────────────────────────

def test_eval_set_matches_adk_schema():
    eval_set = _eval_set()
    ids = [c.eval_id for c in eval_set.eval_cases]
    assert ids == ["text_in_drei_stichpunkten", "praeferenz_speichern",
                   "praeferenz_wird_angewendet", "session_state_anzeigen"]
    for case in eval_set.eval_cases:
        # app_name = Ordnername, so findet adk web die Sessions der Fälle
        assert case.session_input.app_name == EVAL_DIR.name
        for inv in case.conversation:
            assert inv.final_response and inv.final_response.parts[0].text, case.eval_id
            assert inv.rubrics, f"{case.eval_id}: jede Invocation hat eigene Rubriken"


def test_every_case_has_its_own_user():
    # State mit "user:"-Präfix gilt für alle Sessions eines Benutzers. Teilen sich
    # Fälle eine user_id, landet z. B. die in praeferenz_speichern gespeicherte
    # Präferenz in den anderen (parallel laufenden) Fällen.
    users = [c.session_input.user_id for c in _eval_set().eval_cases]
    assert len(users) == len(set(users))


def test_expected_tools_exist_in_the_agent():
    available = {_tool_name(t) for t in summarizer_agent.tools}
    for case in _eval_set().eval_cases:
        for inv in case.conversation:
            for call in inv.intermediate_data.tool_uses:
                assert call.name in available, f"{case.eval_id}: Tool {call.name} fehlt im Agenten"


def test_config_uses_the_criteria_from_the_lecture():
    criteria = json.loads(CONFIG.read_text(encoding="utf-8"))["criteria"]
    assert set(criteria) == {"tool_trajectory_avg_score", "final_response_match_v2",
                             "rubric_based_final_response_quality_v1"}
    assert criteria["tool_trajectory_avg_score"] == {"threshold": 1.0, "match_type": "EXACT", "ignore_args": True}
    rubric_ids = {r["rubric_id"] for r in criteria["rubric_based_final_response_quality_v1"]["rubrics"]}
    assert rubric_ids == {"user_intent", "groundedness", "conciseness", "tone"}
    _config()  # validiert gegen das ADK-Schema


# ── Offline: Trajektorien-Prüfung wie konfiguriert (EXACT, Argumente ignoriert) ─

def _inv(*calls: tuple[str, dict]) -> Invocation:
    return Invocation(
        user_content=types.Content(role="user", parts=[types.Part(text="x")]),
        intermediate_data=IntermediateData(
            tool_uses=[types.FunctionCall(name=n, args=a) for n, a in calls]),
    )


def _trajectory_status(actual: Invocation, expected: Invocation) -> EvalStatus:
    criterion = _config().criteria["tool_trajectory_avg_score"]
    evaluator = TrajectoryEvaluator(eval_metric=EvalMetric(
        metric_name="tool_trajectory_avg_score", criterion=criterion))
    return evaluator.evaluate_invocations([actual], [expected]).overall_eval_status


def test_trajectory_ignores_the_wording_of_tool_arguments():
    expected = _inv(("save_summary_preferences", {"preferences": "in English, at most two sentences"}))
    actual = _inv(("save_summary_preferences", {"preferences": "English, max. 2 sentences"}))
    assert _trajectory_status(actual, expected) == EvalStatus.PASSED


@pytest.mark.parametrize("actual", [
    _inv(),                                                     # Tool nicht aufgerufen
    _inv(("show_session_state", {})),                           # falsches Tool
    _inv(("save_summary_preferences", {}), ("show_session_state", {})),  # zusätzliches Tool
])
def test_trajectory_fails_on_a_different_tool_path(actual):
    expected = _inv(("save_summary_preferences", {"preferences": "x"}))
    assert _trajectory_status(actual, expected) == EvalStatus.FAILED


def test_no_tools_expected_means_a_tool_call_fails():
    assert _trajectory_status(_inv(("search_knowledge_base", {"query": "x"})), _inv()) == EvalStatus.FAILED


# ── Live: Agent und Judge wirklich ausführen ─────────────────────────────────

@pytest.mark.agent_eval
@pytest.mark.asyncio
@pytest.mark.skipif(os.getenv("RUN_AGENT_EVALS") != "1",
                    reason="Live-Evaluation (Gemini): RUN_AGENT_EVALS=1 uv run pytest -m agent_eval --no-cov")
async def test_summarizer_passes_the_eval_set():
    from google.adk.evaluation.agent_evaluator import AgentEvaluator

    from evals.summarizer_agent.agent import root_agent  # setzt den Judge auf den Endpunkt "eu"

    # Wirft AssertionError mit den Scores, wenn ein Fall seine Schwelle verfehlt.
    await AgentEvaluator.evaluate(
        agent_module=root_agent,
        eval_dataset_file_path_or_dir=str(EVAL_SET),
        num_runs=1,
    )
