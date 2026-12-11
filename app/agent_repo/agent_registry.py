"""Agent registry – maps agent_id to agent instances and display metadata.

To add a new agent:
  1. Create a new sub-package under agent_repo/
  2. Import the agent here
  3. Add an entry to AGENT_REGISTRY
"""

from google.adk.agents import BaseAgent

from app.agent_repo.greeting_agent import greeting_agent
from app.agent_repo.summarizer_agent import summarizer_pipeline
from app.agent_repo.event_agent import event_agent
from app.agent_repo.memory_agent import memory_agent
from app.agent_repo.knowledge_agent import knowledge_agent
from app.agent_repo.concept_team import concept_team
from app.agent_repo.concept_team.render import INTRO as CONCEPT_TEAM_INTRO


AGENT_REGISTRY: dict[str, dict] = {
    "greeting_agent": {
        "agent": greeting_agent,
        "label": "Welcome",
        "description": "Welcomes students and helps them get started.",
        "icon": "👋",
    },
    "summarizer_agent": {
        "agent": summarizer_pipeline,  # summarizer + external A2A critic
        "label": "Summarizer",
        "description": "Summarizes texts, documents and web content; an external A2A critic evaluates each summary.",
        "icon": "📝",
        "has_artifacts": True,
    },
    "event_agent": {
        "agent": event_agent,
        "label": "Events",
        "description": "Shows the events of the next weekend in Switzerland (Eventfrog via MCP); remembers your home town.",
        "icon": "🎟️",
        "has_memory": True,
    },
    "memory_agent": {
        "agent": memory_agent,
        "label": "Memory",
        "description": "Personal assistant that remembers you across sessions (Vertex AI Memory Bank).",
        "icon": "🧠",
        "has_memory": True,
    },
    "knowledge_agent": {
        "agent": knowledge_agent,
        "label": "Knowledge",
        "description": "Answers questions about the course content from the RAG knowledge base (Agent Platform RAG Engine).",
        "icon": "📚",
        "has_rag": True,
    },
    "concept_team": {
        "agent": concept_team,  # dynamic workflow: researcher → concept architect ⇄ challenger
        "label": "Concept Team",
        "description": "Researches a topic, works it out into a solution concept and lets a challenger review it until it holds up.",
        "icon": "🧭",
        "has_artifacts": True,
        # Static greeting: a workflow run takes minutes, so the UI shows this
        # text on an agent switch instead of asking the agent to introduce itself.
        "intro": CONCEPT_TEAM_INTRO,
    },
}

_UI_FLAGS = ("has_artifacts", "has_memory", "has_rag")


def get_agent(agent_id: str) -> BaseAgent:
    """Look up an agent by ID. Raises KeyError if not found."""
    entry = AGENT_REGISTRY[agent_id]
    return entry["agent"]


def list_agents() -> list[dict]:
    """Return metadata for all registered agents (for the UI).

    The UI also understands the optional flags ``has_artifacts``,
    ``has_memory`` and ``has_rag``; when set to True it shows the
    corresponding panel for that agent. An optional ``intro`` text is shown
    on an agent switch instead of asking the agent to introduce itself.
    """
    return [
        {
            "id": agent_id,
            "label": meta["label"],
            "description": meta["description"],
            "icon": meta["icon"],
            **{flag: True for flag in _UI_FLAGS if meta.get(flag)},
            **({"intro": meta["intro"]} if meta.get("intro") else {}),
        }
        for agent_id, meta in AGENT_REGISTRY.items()
    ]
