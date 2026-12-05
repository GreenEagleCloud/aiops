"""Event agent – lists the events of the next weekend in Switzerland (Eventfrog via MCP)."""

from google.adk.agents import LlmAgent
from google.genai import types

from app import config
from app.agent_repo.event_agent.prompt import EVENT_AGENT_INSTRUCTION
from app.context.mcp import create_event_toolset

_events = create_event_toolset()

event_agent = LlmAgent(
    name="event_agent",
    model=config.DEFAULT_LLM_MODEL,
    description="Lists the events of the next weekend in Switzerland (Eventfrog).",
    instruction=EVENT_AGENT_INSTRUCTION,
    # The agent only selects filters and formats a list: low thinking is enough
    # and noticeably faster.
    generate_content_config=types.GenerateContentConfig(
        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
    ),
    tools=[*([_events] if _events else [])],
)
