"""Session state: save and load state variables (short-term memory).

``session.state`` is a key-value scratchpad that ADK persists with the session.
The key prefix decides the scope (see ``google.adk.sessions.State``):

===============  ==========================================================
``key``          this session only
``user:key``     all sessions of this user in this app
``app:key``      all users and sessions of this app
``temp:key``     the current invocation only, never persisted
===============  ==========================================================

State is changed only through a context (``tool_context.state`` /
``callback_context.state``); ADK records the change as ``state_delta`` in the
event, so it is persisted and traceable. Writing ``session.state`` directly
from outside a run is not persisted.

Three ways the summarizer uses state:

- **Tools** (this module): ``save_summary_preferences`` writes ``user:`` state,
  ``show_session_state`` reads all scopes so the user can inspect them.
- **Callback**: ``track_turn`` counts turns in every scope before each run.
- **Agent config**: ``output_key="last_summary"`` stores the final answer, and
  the instruction template ``{user:summary_preferences?}`` loads state into the
  system prompt (see summarizer_agent/prompt.py).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.sessions.state import State
from google.adk.tools import ToolContext

SUMMARY_PREFERENCES_KEY = f"{State.USER_PREFIX}summary_preferences"
TURN_COUNT_KEY = "turn_count"                               # session scope
USER_TURN_COUNT_KEY = f"{State.USER_PREFIX}turn_count"      # user scope
APP_TURN_COUNT_KEY = f"{State.APP_PREFIX}turn_count"        # app scope
TURN_STARTED_AT_KEY = f"{State.TEMP_PREFIX}turn_started_at"  # this invocation only

_MAX_VALUE_CHARS = 300


def _scope(key: str) -> str:
    for prefix in (State.APP_PREFIX, State.USER_PREFIX, State.TEMP_PREFIX):
        if key.startswith(prefix):
            return prefix.rstrip(":")
    return "session"


def _preview(value: Any) -> Any:
    """Keep short values as they are; truncate long strings for display."""
    if isinstance(value, str) and len(value) > _MAX_VALUE_CHARS:
        return value[:_MAX_VALUE_CHARS] + f"... ({len(value)} chars)"
    return value


def group_state_by_scope(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Group a state dict into session / user / app / temp scopes."""
    grouped: dict[str, dict[str, Any]] = {"session": {}, "user": {}, "app": {}, "temp": {}}
    for key, value in state.items():
        grouped[_scope(key)][key] = _preview(value)
    return grouped


async def save_summary_preferences(preferences: str, tool_context: ToolContext) -> dict:
    """Save how the user wants summaries to be written, for this and all later sessions.

    Use it when the user states a lasting preference, e.g. "always answer in
    3 bullet points", "write for managers", "summaries in English please".
    Pass an empty string to delete the saved preferences.

    Args:
        preferences: The complete set of preferences as one short sentence,
            e.g. "3 bullet points, in English, for a non-technical audience".

    Returns:
        status, the state key and the saved value.
    """
    preferences = preferences.strip()
    tool_context.state[SUMMARY_PREFERENCES_KEY] = preferences or None
    return {
        "status": "deleted" if not preferences else "saved",
        "key": SUMMARY_PREFERENCES_KEY,
        "value": preferences or None,
    }


async def show_session_state(tool_context: ToolContext) -> dict:
    """Show the current session state (all state variables, grouped by scope).

    Use it when the user asks what is stored in the session or state, or which
    preferences are saved.

    Returns:
        state variables grouped into session, user, app and temp scope.
    """
    return group_state_by_scope(tool_context.state.to_dict())


async def track_turn(callback_context: CallbackContext) -> None:
    """before_agent_callback: count turns in each persistent scope, stamp the start time."""
    state = callback_context.state
    for key in (TURN_COUNT_KEY, USER_TURN_COUNT_KEY, APP_TURN_COUNT_KEY):
        state[key] = (state.get(key) or 0) + 1
    state[TURN_STARTED_AT_KEY] = datetime.now(UTC).isoformat(timespec="seconds")
    return None
