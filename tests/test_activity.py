"""Work-in-progress panel: status updates derived from ADK events (offline)."""

from __future__ import annotations

import pytest
from google.adk.events import Event
from google.genai import types

from app.handlers.activity import activity_metadata, activity_updates, tool_detail, update


def _call(author: str, name: str, **args) -> Event:
    return Event(author=author, content=types.Content(
        role="model", parts=[types.Part(function_call=types.FunctionCall(name=name, args=args))]))


def _text(author: str, text: str) -> Event:
    return Event(author=author, content=types.Content(role="model", parts=[types.Part(text=text)]))


def test_tool_call_marks_the_caller_as_working_with_the_tool_as_detail():
    [u] = activity_updates(_call("researcher", "web_search_agent", request="KI Belegverarbeitung"), "concept_team")
    assert u == {"agent": "researcher", "state": "working", "detail": "Google Search: «KI Belegverarbeitung»"}


def test_tool_response_keeps_the_agent_working():
    ev = Event(author="researcher", content=types.Content(role="user", parts=[types.Part(
        function_response=types.FunctionResponse(name="load_web_page", response={"result": "…"}))]))
    assert activity_updates(ev, "concept_team")[0]["state"] == "working"


def test_final_answer_of_a_sub_agent_marks_it_done_but_not_the_root():
    assert activity_updates(_text("concept_architect", "# Konzept"), "concept_team")[0]["state"] == "done"
    assert activity_updates(_text("concept_team", "🔎 Start"), "concept_team") == []


def test_hidden_structured_handoff_still_marks_done():
    ev = Event(author="challenger", output={"verdict": "ACCEPT"},
               content=types.Content(role="model", parts=[types.Part(text='{"verdict": "ACCEPT"}')]))
    assert activity_updates(ev, "concept_team")[0] == {"agent": "challenger", "state": "done", "detail": "fertig"}


def test_explicit_activity_wins_over_inference():
    ev = _text("concept_team", "✍️ Architekt")
    ev.custom_metadata = activity_metadata(update("researcher", "done", "Dossier fertig", "Researcher"),
                                           {"agent": "", "state": "working"})  # invalid: dropped
    assert activity_updates(ev, "concept_team") == [
        {"agent": "researcher", "state": "done", "detail": "Dossier fertig", "label": "Researcher"}]


def test_user_and_partial_events_carry_no_activity():
    assert activity_updates(Event(author="user", content=types.Content(role="user", parts=[types.Part(text="x")])),
                            "concept_team") == []
    partial = _text("researcher", "Zwischen")
    partial.partial = True
    assert activity_updates(partial, "concept_team") == []


@pytest.mark.parametrize("name,args,expected", [
    ("load_web_page", {"url": "https://example.org"}, "liest die Webseite https://example.org"),
    ("search_knowledge_base", {"query": "RAG"}, "durchsucht die Wissensbasis: «RAG»"),
    ("set_model_response", {}, "formuliert das Ergebnis"),
    ("get_weather", None, "ruft das Tool get_weather auf"),
])
def test_tool_details(name, args, expected):
    assert tool_detail(name, args) == expected


def test_long_details_are_shortened():
    detail = update("researcher", "working", "Google Search: " + "sehr lange Suche " * 20)["detail"]
    assert len(detail) <= 90 and detail.endswith("…")
