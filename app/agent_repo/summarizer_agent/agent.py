"""Summarizer agent – summarizes pasted texts, uploaded documents and web content."""

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.tools import load_artifacts

from app.agent_repo.models import gemini
from app.context.a2a.summary_critic import create_summary_critic
from app.context.artifacts.artifact_tools import save_markdown_document, save_pdf_document
from app.context.rag.rag_tools import search_knowledge_base
from app.context.state import save_summary_preferences, show_session_state, track_turn
from app.agent_repo.summarizer_agent.prompt import SUMMARIZER_AGENT_INSTRUCTION
from app.agent_repo.summarizer_agent.tools import (
    load_web_page,
    event_toolset,
    url_context_tool,
    web_search_tool,
)


summarizer_agent = LlmAgent(
    name="summarizer_agent",
    model=gemini(),
    description=(
        "Agent that summarizes texts, uploaded documents (PDF, TXT, MD, DOCX, ...) "
        "and web content (Google Search, web pages)."
    ),
    instruction=SUMMARIZER_AGENT_INSTRUCTION,
    tools=[
        # Uploaded binary files (e.g. PDFs) are stored as session artifacts by the
        # SaveFilesAsArtifactsPlugin. load_artifacts lets the agent re-open files
        # uploaded in earlier turns (e.g. "summarize the first document again").
        load_artifacts,
        # Save results as downloadable files (artifact service, see artifact_tools.py).
        save_markdown_document,
        save_pdf_document,
        # Web tools – see tools.py for how they differ.
        web_search_tool,   # google_search (built-in, wrapped as AgentTool)
        url_context_tool,  # url_context   (built-in, wrapped as AgentTool)
        load_web_page,     # plain Python function tool, runs in our process
        # Course knowledge base (Agent Platform RAG Engine), see app/context/rag/rag_tools.py.
        search_knowledge_base,
        # Swiss events via MCP server (mcp_servers/eventfrog).
        *([event_toolset] if event_toolset else []),
        # Session state (short-term memory), see app/context/state/state_tools.py.
        save_summary_preferences,  # writes user:summary_preferences
        show_session_state,        # reads all state scopes
    ],
    # The final answer of each turn is stored in session state as "last_summary".
    output_key="last_summary",
    # Counts turns in session / user / app scope and sets temp:turn_started_at.
    before_agent_callback=track_turn,
)


# Evaluation after the summarizer: the external critic (A2A) reviews every answer.
# SequentialAgent runs summarizer_agent first, then the remote critic, in the same
# session — the critic sees the request, the tool results and the summary.
summary_critic = create_summary_critic()
summarizer_pipeline = (
    SequentialAgent(
        name="summarizer_with_critic",
        description="Summarizer followed by an external A2A critic that evaluates the summary.",
        sub_agents=[summarizer_agent, summary_critic],
    )
    if summary_critic
    else summarizer_agent
)
