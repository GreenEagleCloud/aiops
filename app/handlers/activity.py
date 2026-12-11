"""Activity of the agents during a run, for the work-in-progress panel in the chat UI.

Each ADK event is turned into zero or more status updates::

    {"agent": "researcher", "label": "Researcher", "state": "working", "detail": "Google Search: «…»"}

``state`` is one of ``waiting``, ``working`` or ``done``. Two sources:

- **Explicit:** a workflow announces its roles in ``event.custom_metadata["activity"]``
  (see :func:`activity_metadata`), e.g. the concept team before each step.
- **Inferred:** a tool call means the calling agent is working (with the tool as
  detail), a final answer of a sub-agent means it is done.

Pure functions, no I/O: tested in tests/test_activity.py.
"""

from __future__ import annotations

from typing import Any, Literal

ACTIVITY_KEY = "activity"
State = Literal["waiting", "working", "done"]

_MAX_DETAIL = 90


def update(agent: str, state: State, detail: str = "", label: str | None = None) -> dict[str, Any]:
    """One status update; ``label`` is the display name (the UI falls back to the agent id)."""
    item: dict[str, Any] = {"agent": agent, "state": state, "detail": _shorten(detail)}
    if label:
        item["label"] = label
    return item


def activity_metadata(*updates: dict[str, Any]) -> dict[str, Any]:
    """``custom_metadata`` for an event that announces explicit status updates."""
    return {ACTIVITY_KEY: list(updates)}


def _shorten(text: str) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= _MAX_DETAIL else text[: _MAX_DETAIL - 1].rstrip() + "…"


def tool_detail(name: str, args: dict[str, Any] | None) -> str:
    """Human readable description of a tool call (German UI)."""
    args = args or {}
    if name == "web_search_agent":
        return f"Google Search: «{args.get('request', '')}»"
    if name == "load_web_page":
        return f"liest die Webseite {args.get('url', '')}"
    if name == "search_knowledge_base":
        return f"durchsucht die Wissensbasis: «{args.get('query', '')}»"
    if name == "set_model_response":
        return "formuliert das Ergebnis"
    if name == "transfer_to_agent":
        return f"übergibt an {args.get('agent_name', 'einen anderen Agenten')}"
    return f"ruft das Tool {name} auf"


def activity_updates(event: Any, root: str | None) -> list[dict[str, Any]]:
    """Status updates carried by one ADK event.

    Args:
        event: the ADK event.
        root: name of the root agent of the run. Its final answers do not mark
            it as done: a workflow root sends several messages in one run, and
            the end of the run is signalled separately ("done").
    """
    explicit = (event.custom_metadata or {}).get(ACTIVITY_KEY)
    if explicit:
        return [u for u in explicit if isinstance(u, dict) and u.get("agent") and u.get("state")]

    author = event.author
    if not author or author == "user" or event.partial:
        return []

    calls = event.get_function_calls()
    if calls:
        return [update(author, "working", tool_detail(c.name, c.args)) for c in calls]
    if event.get_function_responses():
        return [update(author, "working", "wertet die Ergebnisse aus")]
    if author != root and event.is_final_response() and (event.content or event.output is not None):
        return [update(author, "done", "fertig")]
    return []
