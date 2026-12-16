# Event agent — tools from an MCP server, plus long-term memory

Lists the events of the next weekend in Switzerland. The event data comes from the
[Eventfrog MCP server](../mcp_servers/eventfrog/README.md); the agent reaches it through ADK's
`McpToolset`. It also remembers the user's home town and favourite categories with Memory Bank.

| | |
|---|---|
| Code | [app/agent_repo/event_agent/](../app/agent_repo/event_agent/) |
| MCP client | [app/context/mcp/event_toolset.py](../app/context/mcp/event_toolset.py) |
| MCP server | [mcp_servers/eventfrog/](../mcp_servers/eventfrog/) (port 8001, path `/mcp`) |
| Memory | `memory_tools(memorize=False)` and `auto_save_to_memory`, see [memory_agent.md](memory_agent.md) |
| UI | agent **Events** 🎟️, with the memory panel (`has_memory`) |

## Architecture

```mermaid
flowchart LR
    A[event_agent] -- McpToolset<br/>Streamable HTTP --> S[eventfrog-mcp<br/>:8001/mcp]
    S -- HTTPS --> E[Eventfrog Public API]
    A -- preload / load_memory / remember_fact --> MB[(Memory Bank)]
```

1. **Discovery.** `create_event_toolset()` builds an `McpToolset` with
   `StreamableHTTPConnectionParams(url=EVENTS_MCP_URL, timeout=10.0)`. ADK calls `tools/list`
   and exposes each server tool as an ADK tool.
2. **Filter.** `tool_filter` limits the agent to `events_wochenende`, `events_am_tag`,
   `events_zeitraum` and `kategorien`.
3. **Call.** A function call of the model becomes an MCP `tools/call`. The server queries the
   Eventfrog API and returns Markdown-ready text.
4. **No server.** If `EVENTS_MCP_URL` is empty, the toolset is `None` and the agent runs
   without event tools. If the server is unreachable, ADK logs an error; the prompt tells the
   agent to report it instead of inventing events.

Each agent gets its own `McpToolset` instance, i.e. its own MCP session. The
[summarizer](summarizer_agent.md) uses the same server.

## Where the server runs

| Environment | How | `EVENTS_MCP_URL` |
|---|---|---|
| Local | started by `agentic_ai_main.py` as a child process ([app/local_services.py](../app/local_services.py)), or `docker compose up -d` | `http://localhost:8001/mcp` |
| Cloud Run | sidecar container in the same service ([deploy/service.yaml](../deploy/service.yaml)) | `http://localhost:8001/mcp` |

The server needs `EVENTFROG_API_KEY`; on Cloud Run it comes from the secret `eventfrog-api-key`.

## Prompt rules

From [prompt.py](../app/agent_repo/event_agent/prompt.py):

- Call `events_wochenende` for **every** request; never answer from memory.
- Map the user's wishes to filters: `stadt`, `kategorie`, `suchbegriff`, `nur_verfuegbar`,
  `umkreis_km`, `mit_freitag`, `wochen_spaeter`. The tool parameters are German because the
  server and the Eventfrog data are Swiss German.
- Unknown category → pick the closest one from the list the tool returns and call again.
- No city named but the home town is known → use it (or the nearest larger town) and say so.
- When the user mentions where they live or what they like, save it with `remember_fact`.
- Output: one heading per day, events as a list with time, name, category, venue, price and the
  ticket link exactly as returned.

## Design choices

- **Low thinking level.** The agent only picks filters and formats a list, so
  `ThinkingLevel.LOW` is enough and answers noticeably faster.
- **No `memorize_session`.** The event agent only needs single facts (home town, categories);
  `remember_fact` and auto-save cover that.

## Try it

```text
You: I live in Biberist. What's on next weekend?
     → remember_fact("The user lives in Biberist near Solothurn.")
     → events_wochenende(stadt="Solothurn", umkreis_km=15)
UI:  New session
You: Any concerts on Saturday?
     → events_wochenende(stadt="Solothurn", kategorie="Konzert", mit_freitag=false)
```

An alternative server for Ticketcorner exists in [mcp_servers/ticketcorner/](../mcp_servers/ticketcorner/README.md);
it offers the same tool names (without `kategorien`).
