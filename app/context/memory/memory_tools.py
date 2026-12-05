"""Memory tools and callbacks shared by all agents with long-term memory
(memory_agent, event_agent). Add them to an agent with ``memory_tools()``.

Built-in ADK tools:
- ``load_memory``: a function tool the model calls itself with a search query.
- ``PreloadMemoryTool`` (subclassed here as ``MemoryPreloadTool``): runs before every
  model call, searches Memory Bank with the user's message and adds the matching
  facts to the request. The built-in version inserts them as the newest user message
  after a tool result, so after e.g. ``memorize_session`` the model answered the
  memory block as if a new conversation had started. Our subclass puts them into the
  system instruction instead and searches only once per turn.

Own tools (this module):
- ``memorize_session``: sends the whole session to Memory Bank, which extracts and
  consolidates facts (``memories.generate``; we wait until it is done).
- ``remember_fact``: stores one explicit fact directly (``memories.create``).

Callback:
- ``auto_save_to_memory``: after each turn, this turn's events are ingested
  (``memories.ingest_events``) in the background, so memories also grow without
  the user asking.
"""

from __future__ import annotations

import asyncio

import structlog
from google.adk.agents.callback_context import CallbackContext
from google.adk.memory.memory_entry import MemoryEntry
from google.adk.tools import ToolContext
from google.adk.tools.preload_memory_tool import PreloadMemoryTool
from google.genai import types

from app import config

logger = structlog.get_logger(__name__)
_background: set[asyncio.Task] = set()  # keep references so tasks are not garbage-collected


class MemoryPreloadTool(PreloadMemoryTool):
    """preload_memory that adds the memories to the system instruction (once per turn)."""

    def __init__(self) -> None:
        super().__init__()
        self._cache: dict[str, str] = {}  # invocation_id → memory block (last few turns)

    async def process_llm_request(self, *, tool_context, llm_request) -> None:
        key = tool_context.invocation_id
        if key not in self._cache:
            query = " ".join(p.text for p in (tool_context.user_content.parts if tool_context.user_content else [])
                             if p.text).strip()
            block = ""
            if query:
                try:
                    response = await tool_context.search_memory(query)
                    facts = [p.text for m in response.memories for p in (m.content.parts or []) if p.text]
                    if facts:
                        block = ("LONG-TERM MEMORY — facts about the user from earlier sessions "
                                 "(may be relevant to the current message):\n" + "\n".join(f"- {f}" for f in facts))
                except Exception:
                    logger.warning("Memory preload failed", exc_info=True)
            if len(self._cache) > 100:
                self._cache.clear()
            self._cache[key] = block
        if self._cache[key]:
            llm_request.append_instructions([self._cache[key]])


async def memorize_session(tool_context: ToolContext) -> dict:
    """Save this whole conversation to long-term memory. Memory Bank extracts the
    important facts about the user (preferences, projects, personal details).

    Returns:
        status and the number of conversation events that were processed.
    """
    events = [e for e in tool_context.session.events if e.content]
    try:
        # wait_for_completion → GenerateMemories path, returns when the facts exist.
        await tool_context.add_events_to_memory(events=events, custom_metadata={"wait_for_completion": True})
    except Exception as e:  # noqa: BLE001 - report to the model instead of failing the turn
        logger.warning("memorize_session failed", exc_info=True)
        return {"status": "error", "error": str(e)}
    return {"status": "success", "events_processed": len(events)}


async def remember_fact(fact: str, tool_context: ToolContext) -> dict:
    """Store one explicit fact about the user in long-term memory.

    Args:
        fact: One short, self-contained sentence in the third person,
            e.g. "The user's favourite city is Lucerne."

    Returns:
        status of the operation.
    """
    fact = fact.strip()
    if not fact:
        return {"status": "error", "error": "empty fact"}
    try:
        await tool_context.add_memory(
            memories=[MemoryEntry(content=types.Content(role="user", parts=[types.Part(text=fact)]))]
        )
    except Exception as e:  # noqa: BLE001
        logger.warning("remember_fact failed", exc_info=True)
        return {"status": "error", "error": str(e)}
    return {"status": "success", "stored": fact}


async def auto_save_to_memory(callback_context: CallbackContext) -> None:
    """after_agent_callback: ingest this turn's events into Memory Bank (non-blocking)."""
    if not config.MEMORY_AUTO_SAVE:
        return None
    invocation_id = callback_context.invocation_id
    events = [e for e in callback_context.session.events
              if e.invocation_id == invocation_id and e.content]
    if not events:
        return None

    async def _save() -> None:
        try:
            await callback_context.add_events_to_memory(events=events)
            logger.info("Turn saved to memory", events=len(events))
        except Exception:
            logger.warning("Auto-save to memory failed", exc_info=True)

    task = asyncio.create_task(_save())  # the user does not wait for memory ingestion
    _background.add(task)
    task.add_done_callback(_background.discard)
    return None


def memory_tools(*, memorize: bool = True) -> list:
    """The memory tool set for an agent: preload + search + save.

    Use together with ``after_agent_callback=auto_save_to_memory``.
    """
    from google.adk.tools import load_memory

    tools = [MemoryPreloadTool(), load_memory, remember_fact]
    if memorize:
        tools.append(memorize_session)
    return tools
