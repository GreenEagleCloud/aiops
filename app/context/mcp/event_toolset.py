"""Event MCP toolset (server: mcp_servers/eventfrog, started via docker-compose.yml).

McpToolset connects to the MCP server over Streamable HTTP, lists its tools
(MCP ``tools/list``) and exposes each one as an ADK tool; calls are forwarded
as MCP ``tools/call``. If the server is unreachable, ADK logs an error and the
agent runs without these tools.
"""

from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

from app import config

EVENT_TOOLS = ["events_wochenende", "events_am_tag", "events_zeitraum", "kategorien"]


def create_event_toolset(tools: list[str] | None = None) -> McpToolset | None:
    """Return a new toolset for the event MCP server, or None if disabled.

    Each agent gets its own instance (own MCP session). ``tools`` restricts which
    server tools the agent sees (default: all of EVENT_TOOLS).
    """
    if not config.EVENTS_MCP_URL:
        return None
    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=config.EVENTS_MCP_URL,
            timeout=10.0,
        ),
        tool_filter=tools or EVENT_TOOLS,
    )
