# Backend architecture: FastAPI and WebSocket

Investigation for hands-on slide 141. Describes how a chat message travels from the
browser over the WebSocket connection and FastAPI to the ADK runner, and how the agent's
response gets back to the UI. How the runner works internally is described in
[adk_runner.md](adk_runner.md).

## Overview

```text
Browser (app/ui/chat.html + js/chat.js)
   │  GET /                      → chat.html
   │  GET /static/...            → JS, CSS, fonts
   │  GET/POST /api/v1/...       → agent list, artifacts, session, memories, RAG
   │  WebSocket /api/v1/ws/chat  → chat (both directions)
   ▼
FastAPI (agentic_ai_main.py → app/api/fastapi_app.py)
   ├─ agent_router  (app/api/v1/agent_router.py)       REST
   └─ ws_router     (app/api/v1/ws_router.py)          WebSocket
          ▼
   WebSocketConnectionHandler (app/handlers/ws_connection_handler.py)
          │  one AgentTeamHandler per connection
          ▼
   AgentTeamHandler (app/handlers/agent_team_handler.py)
          │  Runner.run_async(...) → event stream
          ▼
   ADK Runner ── SessionService, ArtifactService, MemoryService
          │
          ├─ Gemini (Agent Platform)
          ├─ MCP server eventfrog-mcp      (port 8001, child process locally, sidecar on Cloud Run)
          ├─ A2A critic summary-critic     (port 8010, child process locally, sidecar on Cloud Run)
          └─ RAG Engine, Memory Bank, Cloud Storage
```

## Starting the application

- **Locally:** `uv run python agentic_ai_main.py` configures logging, builds the app with
  `create_app()`, starts the MCP server and the A2A critic as child processes
  ([local_services.py](../app/local_services.py)) and then runs `uvicorn` with reload on
  port 8000.
- **Cloud Run:** the container starts `uvicorn agentic_ai_main:app` on port 8080. The MCP
  server and the critic run there as sidecars in the same service
  ([deploy/README.md](../deploy/README.md)).

`create_app()` in [fastapi_app.py](../app/api/fastapi_app.py) sets up:

1. OpenTelemetry (`configure_telemetry`), see [observability.md](observability.md)
2. `/static` for the UI files, with `Cache-Control: no-cache`, so the browser does not
   keep an old `chat.js` after a change
3. the REST router and the WebSocket router
4. `/` (chat page), `/health` (Cloud Run probes) and `/favicon.ico`

## REST endpoints

| Method and path | Purpose |
|---|---|
| `GET /api/v1/agents` | Agents from the registry for the sidebar |
| `GET /api/v1/artifacts?agent_id=` | Artifacts of the current session |
| `GET /api/v1/artifacts/download` | Download one artifact |
| `GET /api/v1/session?agent_id=` | Session with state (grouped by prefix) and events |
| `GET /api/v1/memories?agent_id=` | Memories from the Memory Bank |
| `GET`/`POST`/`DELETE /api/v1/rag/...` | List, import, upload and delete documents of the RAG knowledge base |

## The WebSocket protocol

The UI opens `ws://` or `wss://<host>/api/v1/ws/chat`. All messages are JSON.

**Browser → server**

| Message | Effect |
|---|---|
| `{"action": "select_agent", "agent_id": "..."}` | Switch agent; its previous session is resumed |
| `{"action": "new_session"}` | New session for the active agent |
| `{"action": "message", "message": "...", "files": [...]}` | Chat message; files as Base64 with `name` and `mime` |

**Server → browser**

| Message | Meaning |
|---|---|
| `{"type": "agent_ready", "agent_id", "session_id"}` | Agent ready (after connect, switch or new session) |
| `{"type": "activity", "agent", "state", "detail", "label"}` | Progress for the progress panel (`waiting`, `working`, `done`) |
| `{"type": "partial", "author", "content"}` | Intermediate text of an agent |
| `{"type": "final", "author", "content"}` | Final answer of an agent (pipelines send one per agent) |
| `{"type": "error", "author": "system", "content"}` | Error |
| `{"type": "done"}` | Turn complete; the UI enables the input field again |

## Path of a message

1. **Connect:** `WebSocketConnectionHandler.handle()` accepts the connection, creates an
   `AgentTeamHandler` and builds the runner for the default agent (`DEFAULT_AGENT_ID`,
   `greeting_agent` by default). Then it sends `agent_ready`.
2. **Receive:** the loop reads text from the socket, parses the JSON and branches on
   `action`.
3. **Prepare the message:** `_handle_message()` decodes the Base64 files.
   `AgentTeamHandler._build_user_content()` turns them into a `Content` object: text files
   and Word documents as text, PDFs and images as `inline_data`.
4. **Run the agent:** `stream_agent_response()` calls `runner.run_async()` and translates
   every event into `activity`, `partial` or `final` messages.
5. **Push to the UI:** each message goes to the browser immediately via `ws.send_json()`,
   while the agent is still working. `done` follows at the end.
6. **Display:** `ws.onmessage` in [chat.js](../app/ui/js/chat.js) appends text to the
   agent's speech bubble and updates the progress panel. On `done` it enables the input
   field and reloads the panel that is currently open (Artifacts, Memory or Session) via REST.
7. **Connection loss:** the UI reconnects with exponentially growing delays (1 s to 30 s,
   at most 10 attempts). Because the `SessionHandler` is a singleton, it finds the same
   session again, as long as the request reaches the same instance.

## Why WebSocket instead of individual HTTP requests

- A turn can take minutes (Concept Team, web search, A2A critic). Over the open
  connection, intermediate results arrive immediately, without polling.
- Several agents answer in the same turn (summarizer and critic); each answer appears as
  soon as it is ready.
- The progress panel shows live which agent is using which tool.

## Impact on Cloud Run

In [service.yaml](../deploy/service.yaml):

- `timeoutSeconds: 900` also limits the duration of a WebSocket connection; after that,
  the UI reconnects.
- `run.googleapis.com/sessionAffinity: "true"` routes a browser to the same instance
  whenever possible, because the mapping agent → session lives in the memory of the
  instance.
- `containerConcurrency: 80` counts every open WebSocket connection as a request.
- With `cpu-throttling: true` the instance only has CPU while a request is open; an open
  WebSocket connection counts as one.

## Findings

- **Session mapping per instance.** `SessionHandler._agent_session_mapping` lives in
  memory. The sessions themselves survive thanks to `VertexAiSessionService`, but another
  instance or a restart starts with new sessions. Session affinity reduces this but does
  not guarantee it.
- **One shared user.** All browsers share `config.USER_ID` and therefore the same session
  per agent. Several people would need a login and a session mapping per person.
- **A turn blocks the connection.** While a turn runs, the loop reads no further
  messages; an agent switch waits until `done` has been sent.
- **`_active_connections` is maintained but not used.** The list is meant for future
  broadcasts.

## Try it yourself

- Browser developer tools → Network → `ws/chat` → Messages: shows the protocol live.
- `uv run python agentic_ai_main.py` logs "User message received" per turn, followed by
  "Session after turn" with state and events.
- `http://localhost:8000/docs` shows the REST endpoints (FastAPI's OpenAPI page).
