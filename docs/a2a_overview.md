# A2A — Agent2Agent protocol and the Python library `a2a-sdk`

## What A2A is

An open protocol (started by Google in 2025, now a Linux Foundation project) that lets
**agents talk to other agents** over HTTP, independent of the framework they are built
with (ADK, LangGraph, CrewAI, ...). The remote agent is an **opaque peer**: the caller
does not see its prompts, tools or memory, only its public description and answers.

| | MCP | A2A |
|---|---|---|
| Connects | an agent ↔ tools / data | an agent ↔ another agent |
| Other side | deterministic functions | autonomous, possibly long-running agent |
| In this repo | `mcp_servers/eventfrog` → event tools | `external_agents/summary_critic` → evaluation |

## Core concepts

| Concept | Meaning |
|---|---|
| **Agent Card** | JSON at `/.well-known/agent-card.json`: name, description, URL, skills, input/output modes, capabilities (streaming, push), security schemes. Used for discovery. |
| **Message** | one turn, `role` = user/agent, made of **Parts**: `TextPart`, `FilePart` (bytes or URI), `DataPart` (JSON) |
| **Task** | unit of work with id, `contextId` (conversation) and state: `submitted → working → (input-required / auth-required) → completed / failed / canceled / rejected` |
| **Artifact** | result produced by a task (also made of Parts) |
| **Transport** | JSON-RPC 2.0 over HTTP(S) (default), also REST and gRPC |
| **Methods** | `message/send` (blocking), `message/stream` (Server-Sent Events: status and artifact updates), `tasks/get`, `tasks/cancel`, push-notification config (webhooks for long tasks) |

## The Python library (`pip install a2a-sdk`, here 0.3.x via `google-adk[a2a]`)

| Module | Content |
|---|---|
| `a2a.types` | Pydantic models of the spec: `AgentCard`, `AgentSkill`, `Message`, `Part`, `Task`, `TaskState`, `Artifact`, ... |
| `a2a.server.agent_execution` | `AgentExecutor` — you implement `execute(context, event_queue)` and `cancel(...)`; `RequestContext` holds the incoming message |
| `a2a.server.request_handlers` | `DefaultRequestHandler` — implements the protocol methods on top of your executor |
| `a2a.server.tasks` | `TaskStore` (in-memory, database), `TaskUpdater` (emit status/artifact updates), push notifications |
| `a2a.server.apps` | ready-made ASGI apps: `A2AStarletteApplication`, `A2AFastAPIApplication` (JSON-RPC), REST app |
| `a2a.client` | `A2ACardResolver` (fetch card), `ClientFactory` + `ClientConfig` (transport, streaming, httpx client) → `Client.send_message(...)` |

A plain SDK server (without ADK) is: `AgentCard` + your `AgentExecutor` →
`DefaultRequestHandler(executor, InMemoryTaskStore())` → `A2AStarletteApplication(card, handler).build()` → uvicorn.

## How ADK uses it

| Direction | ADK API | Used in |
|---|---|---|
| **Expose** an ADK agent as A2A server | `google.adk.a2a.utils.agent_to_a2a.to_a2a(agent, host, port, protocol)` → Starlette app. Builds the agent card from the agent (name, description, skills) and wraps the agent in an `A2aAgentExecutor` with its own `Runner`. | `external_agents/summary_critic/critic_agent.py` |
| **Call** a remote A2A agent | `google.adk.agents.remote_a2a_agent.RemoteA2aAgent(name, agent_card=<url of card>)` — a proxy sub-agent: converts the session events to an A2A message, sends it, converts the reply back to ADK events | `app/context/a2a/summary_critic.py` |

Because `RemoteA2aAgent` is a normal `BaseAgent`, it can be a sub-agent, part of a
`SequentialAgent`/`ParallelAgent`, or wrapped with `AgentTool`.

## Our setup

```
Chat UI ─▶ SequentialAgent "summarizer_with_critic"
              ├─ summarizer_agent (LlmAgent, local)
              └─ summary_critic  (RemoteA2aAgent) ──A2A JSON-RPC──▶ summary critic service
                                                                     (Docker :8010 or HF Space)
```

Lessons learned:
- `ClientConfig(streaming=False)`: with streaming the proxy produced three events per call
  (an echo of the request, a status update and the final artifact), so the critique appeared
  twice in the chat. Non-streaming returns one task → one event.
- The card's `url` must be the address **clients** use (on Hugging Face `https://<space>.hf.space:443`),
  not `0.0.0.0:<port>`. The service derives it from `SPACE_HOST` / `A2A_PUBLIC_*`.
- `to_a2a` only *describes* security schemes in the card; enforcing them is up to you
  (here: a small bearer-token middleware, `A2A_API_KEY`).
- If the remote agent is unreachable, `RemoteA2aAgent` yields an error event instead of
  raising, so the summary is still shown.
- Files uploaded in the app are stored as artifacts (`gs://` references). A critic on
  Hugging Face has no access to that bucket; the prompt then makes it rate only form and
  plausibility and say so (pasted text and web-tool results are sent in full).
