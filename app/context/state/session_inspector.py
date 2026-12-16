"""Session inspection: turn an ADK ``Session`` into a compact, JSON-friendly view.

A session is the chronological list of events of one conversation plus its
state. Every event has an author (``user`` or an agent name), belongs to one
invocation (= one user turn), and carries content (text, function calls or
function responses) and actions (``state_delta``, ``artifact_delta``,
``transfer_to_agent``, ...). Used by ``GET /api/v1/session`` (Session panel in
the UI) and by the session log after each turn.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from google.adk.events import Event
from google.adk.sessions import Session

from app.context.state.state_tools import group_state_by_scope

_PREVIEW_CHARS = 160


def _iso(ts: float | None) -> str | None:
    return datetime.fromtimestamp(ts, UTC).isoformat(timespec="seconds") if ts else None


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= _PREVIEW_CHARS else text[:_PREVIEW_CHARS] + "..."


def describe_event(event: Event) -> dict[str, Any]:
    """One event as {author, kind, preview, ...}; kind is text / tool_call / tool_result / file / action."""
    parts = event.content.parts if event.content and event.content.parts else []
    calls = [p.function_call.name for p in parts if p.function_call]
    results = [p.function_response.name for p in parts if p.function_response]
    files = [p.inline_data.display_name or p.inline_data.mime_type for p in parts if p.inline_data]
    text = "".join(p.text for p in parts if p.text and not p.thought)

    if calls:
        kind, preview = "tool_call", ", ".join(calls)
    elif results:
        kind, preview = "tool_result", ", ".join(results)
    elif text:
        kind, preview = "text", _short(text)
    elif files:
        kind, preview = "file", ", ".join(str(f) for f in files)
    else:
        kind, preview = "action", ""

    described: dict[str, Any] = {
        "id": event.id,
        "invocation_id": event.invocation_id,
        "author": event.author,
        "timestamp": _iso(event.timestamp),
        "kind": kind,
        "preview": preview,
        "final": event.is_final_response(),
    }
    actions = event.actions
    if actions and actions.state_delta:
        described["state_delta"] = sorted(actions.state_delta)
    if actions and actions.artifact_delta:
        described["artifact_delta"] = dict(actions.artifact_delta)
    if actions and actions.transfer_to_agent:
        described["transfer_to_agent"] = actions.transfer_to_agent
    return described


def describe_session(session: Session, *, max_events: int | None = None) -> dict[str, Any]:
    """Session metadata, state grouped by scope, and the (last *max_events*) events."""
    events = session.events[-max_events:] if max_events else session.events
    return {
        "id": session.id,
        "app_name": session.app_name,
        "user_id": session.user_id,
        "last_update_time": _iso(session.last_update_time),
        "event_count": len(session.events),
        "invocation_count": len({e.invocation_id for e in session.events}),
        "state": group_state_by_scope(session.state),
        "events": [describe_event(e) for e in events],
    }
