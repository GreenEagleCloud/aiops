"""Web tools for the summarizer agent.

Three ways to get web content into the agent, which differ in *where* the work
happens:

1. ``google_search`` – Gemini built-in tool. The model runs Google searches
   itself (server-side, "grounding"); no Python code of ours runs.
2. ``url_context``   – Gemini built-in tool. The model fetches the given URLs
   itself (server-side) and reads them, incl. PDFs and images.
3. ``load_web_page`` – Plain Python function tool from ADK. The model emits a
   function call, ADK runs ``requests`` + BeautifulSoup *in our process* and
   returns the page text to the model as the function result.

Built-in tools are not ordinary function declarations and the Gemini API does
not reliably allow mixing them with function tools in one request. The ADK
pattern for this is to put each built-in tool into its own small sub-agent and
expose that sub-agent to the main agent as a tool via ``AgentTool``.
"""

from google.adk.agents import LlmAgent
from google.adk.tools import google_search, url_context
from google.adk.tools.agent_tool import AgentTool
from google.adk.tools.load_web_page import load_web_page
from google.genai import types

from app import config
from app.context.mcp import create_event_toolset

# The web sub-agents only fetch and condense content; the main agent does the
# actual summarizing. Low thinking makes them ~3x faster (Gemini otherwise
# "thinks" a lot and fires many extra search queries).
_FAST = types.GenerateContentConfig(
    thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
)


# ── 1. google_search (built-in) wrapped as an agent tool ─────────────────────
web_search_agent = LlmAgent(
    name="web_search_agent",
    model=config.DEFAULT_LLM_MODEL,
    description=(
        "Searches the web with Google Search. Use it for current information, "
        "facts to verify, or background on a topic. Input: a search request."
    ),
    instruction=(
        "Answer the request using Google Search. Return all relevant facts you "
        "found in one complete answer, and list the source URLs you used."
    ),
    tools=[google_search],
    generate_content_config=_FAST,
)

# ── 2. url_context (built-in) wrapped as an agent tool ───────────────────────
url_context_agent = LlmAgent(
    name="url_context_agent",
    model=config.DEFAULT_LLM_MODEL,
    description=(
        "Reads one or more URLs with Gemini's built-in URL context (fetched by "
        "Google, supports HTML, PDF and images). Input: the URL(s) plus what to "
        "extract or summarize."
    ),
    instruction=(
        "Use the URL context tool to read the URLs in the request and answer it "
        "based only on their content. If a URL cannot be retrieved, say so."
    ),
    tools=[url_context],
    generate_content_config=_FAST,
)

web_search_tool = AgentTool(agent=web_search_agent)
url_context_tool = AgentTool(agent=url_context_agent)

# ── 3. load_web_page (function tool, runs locally) ───────────────────────────
# Passing the plain function is enough: ADK wraps it in a FunctionTool and
# derives the tool schema from its signature and docstring.

# ── 4. Event MCP server (MCP toolset, runs in a separate process) ────────────
# See app/context/mcp/event_toolset.py.
event_toolset = create_event_toolset()

__all__ = ["web_search_tool", "url_context_tool", "load_web_page", "event_toolset"]
