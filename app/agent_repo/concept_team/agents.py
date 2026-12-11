"""The concept team's LLM agents: researcher, concept architect, challenger."""

from google.adk.agents import LlmAgent
from google.adk.tools import google_search
from google.adk.tools.agent_tool import AgentTool
from google.adk.tools.load_web_page import load_web_page
from google.genai import types

from app import config
from app.agent_repo.concept_team.prompt import (ARCHITECT_INSTRUCTION, CHALLENGER_INSTRUCTION,
                                                RESEARCHER_INSTRUCTION)
from app.agent_repo.concept_team.schemas import Challenge, Concept
from app.agent_repo.models import gemini
from app.context.rag.rag_tools import search_knowledge_base


def _web_search_tool() -> AgentTool:
    """google_search cannot be combined with other tools in one agent → wrap it as AgentTool."""
    return AgentTool(agent=LlmAgent(
        name="web_search_agent",
        model=gemini(),
        description="Searches the web with Google Search. Input: a search request.",
        instruction=("Answer the request using Google Search. Return all relevant facts you found "
                     "in one complete answer, and list the source titles and URLs you used."),
        tools=[google_search],
        # The search sub-agent only collects facts: low thinking is ~3x faster.
        generate_content_config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
        ),
    ))


# Context isolation: each role sees only the hand-off the workflow passes to
# ctx.run_node(), not the chat history or the other roles' conversations.
researcher = LlmAgent(
    name="researcher",
    model=gemini(),
    description="Researches a topic and writes a fact dossier with sources.",
    instruction=RESEARCHER_INSTRUCTION,
    tools=[_web_search_tool(), load_web_page, search_knowledge_base],
    include_contents="none",
)

concept_architect = LlmAgent(
    name="concept_architect",
    model=gemini(),
    description="Turns the research dossier into a solution concept and revises it after each challenge.",
    instruction=ARCHITECT_INSTRUCTION,
    # No tools on purpose: the concept may only build on the dossier.
    # Structured concept (ladder Warum → Was → Wie → Grenzen + figure data):
    # the workflow code checks the structure, draws the figures and builds
    # Markdown, HTML and PDF from it (ladder.py, figures.py, document.py).
    output_schema=Concept,
    include_contents="none",
)

challenger = LlmAgent(
    name="challenger",
    model=gemini(config.CONCEPT_CHALLENGER_MODEL),
    description="Independent critical reviewer of the solution concept.",
    instruction=CHALLENGER_INSTRUCTION,
    tools=[_web_search_tool()],  # fact-check of central claims
    # Structured verdict: the workflow code decides on ACCEPT / REVISE from it.
    output_schema=Challenge,
    include_contents="none",
)
