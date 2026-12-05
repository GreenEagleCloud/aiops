"""Session state tools and session inspection (hands-on slide 104)."""

from types import SimpleNamespace

import pytest
from google.adk.events import Event, EventActions
from google.adk.sessions import InMemorySessionService
from google.adk.sessions.state import State
from google.genai import types

from app.context.state import (describe_session, group_state_by_scope, save_summary_preferences,
                               show_session_state, track_turn)
from app.context.state.state_tools import SUMMARY_PREFERENCES_KEY


def _ctx(initial: dict | None = None):
    """Minimal stand-in for ToolContext / CallbackContext: only ``state`` is used."""
    return SimpleNamespace(state=State(value=dict(initial or {}), delta={}))


def test_group_state_by_scope_uses_key_prefix():
    grouped = group_state_by_scope(
        {"a": 1, "user:b": 2, "app:c": 3, "temp:d": 4, "long": "x" * 400}
    )
    assert grouped["session"]["a"] == 1
    assert grouped["user"] == {"user:b": 2}
    assert grouped["app"] == {"app:c": 3}
    assert grouped["temp"] == {"temp:d": 4}
    assert grouped["session"]["long"].endswith("(400 chars)")


@pytest.mark.asyncio
async def test_save_and_show_summary_preferences():
    ctx = _ctx()
    result = await save_summary_preferences("  3 bullet points, English ", ctx)
    assert result == {"status": "saved", "key": SUMMARY_PREFERENCES_KEY,
                      "value": "3 bullet points, English"}
    # Written through the State wrapper → recorded as delta (persisted by ADK).
    assert ctx.state._delta[SUMMARY_PREFERENCES_KEY] == "3 bullet points, English"
    shown = await show_session_state(ctx)
    assert shown["user"] == {SUMMARY_PREFERENCES_KEY: "3 bullet points, English"}

    assert (await save_summary_preferences("", ctx))["status"] == "deleted"
    assert ctx.state[SUMMARY_PREFERENCES_KEY] is None


@pytest.mark.asyncio
async def test_track_turn_counts_per_scope():
    ctx = _ctx({"turn_count": 2, "user:turn_count": 5})
    await track_turn(ctx)
    assert ctx.state["turn_count"] == 3
    assert ctx.state["user:turn_count"] == 6
    assert ctx.state["app:turn_count"] == 1
    assert "temp:turn_started_at" in ctx.state


@pytest.mark.asyncio
async def test_user_state_is_shared_between_sessions_but_session_state_is_not():
    svc = InMemorySessionService()
    first = await svc.create_session(app_name="app", user_id="u1")
    await svc.append_event(first, Event(
        author="summarizer_agent", invocation_id="inv-1",
        actions=EventActions(state_delta={"turn_count": 1, SUMMARY_PREFERENCES_KEY: "short"}),
    ))
    second = await svc.create_session(app_name="app", user_id="u1")
    assert second.state.get(SUMMARY_PREFERENCES_KEY) == "short"
    assert "turn_count" not in second.state
    other_user = await svc.create_session(app_name="app", user_id="u2")
    assert SUMMARY_PREFERENCES_KEY not in other_user.state


@pytest.mark.asyncio
async def test_describe_session_lists_events_and_deltas():
    svc = InMemorySessionService()
    session = await svc.create_session(app_name="app", user_id="u1")
    events = [
        Event(author="user", invocation_id="inv-1",
              content=types.Content(role="user", parts=[types.Part(text="Summarize this")])),
        Event(author="summarizer_agent", invocation_id="inv-1",
              content=types.Content(role="model", parts=[types.Part(
                  function_call=types.FunctionCall(name="save_summary_preferences", args={}))])),
        Event(author="summarizer_agent", invocation_id="inv-1",
              content=types.Content(role="model", parts=[types.Part(text="**TL;DR:** ok")]),
              actions=EventActions(state_delta={"last_summary": "**TL;DR:** ok"})),
    ]
    for event in events:
        await svc.append_event(session, event)

    described = describe_session(session)
    assert described["event_count"] == 3
    assert described["invocation_count"] == 1
    assert [e["kind"] for e in described["events"]] == ["text", "tool_call", "text"]
    assert described["events"][1]["preview"] == "save_summary_preferences"
    assert described["events"][2]["state_delta"] == ["last_summary"]
    assert described["state"]["session"]["last_summary"] == "**TL;DR:** ok"
    assert len(describe_session(session, max_events=1)["events"]) == 1
