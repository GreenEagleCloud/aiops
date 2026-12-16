# Memory agent — long-term memory with Vertex AI Memory Bank

A personal assistant that remembers the user **across sessions**: name, role, preferences,
projects, goals and anything the user asks it to remember. It shows how an ADK agent uses a
`memory_service`, the built-in memory tools and its own tools and callbacks to build long-term
memory.

| | |
|---|---|
| Code | [app/agent_repo/memory_agent/](../app/agent_repo/memory_agent/) |
| Memory tools and callback | [app/context/memory/memory_tools.py](../app/context/memory/memory_tools.py) |
| Memory service | [app/context/memory/memory_bank_handler.py](../app/context/memory/memory_bank_handler.py) |
| Agent Runtime (Memory Bank host) | [app/context/agent_engine.py](../app/context/agent_engine.py) |
| UI | agent **Memory** 🧠, with the memory panel (`has_memory`) |

## Short-term vs. long-term memory

| | Session and state | Memory Bank |
|---|---|---|
| Lifetime | one conversation | across conversations, survives restarts |
| Content | all events of the session, key-value state | extracted facts about the user |
| ADK service | `SessionService` | `MemoryService` (`VertexAiMemoryBankService`) |
| Example in this repo | summarizer preferences in `user:` state ([summarizer_agent.md](summarizer_agent.md)) | this agent, the event agent's home town |

"New session" in the UI clears the session. The memories stay and are loaded again in the next
conversation: that is the point of this agent.

## Architecture

```mermaid
flowchart LR
    UI[Browser UI] -- WebSocket --> R[ADK Runner]
    R -- memory_service --> MB[(Vertex AI Memory Bank<br/>in Agent Runtime)]
    R --> A[memory_agent]
    A -- preload / load_memory --> MB
    A -- remember_fact / memorize_session --> MB
    A -. after_agent_callback<br/>auto_save_to_memory .-> MB
    UI -- GET /api/v1/memories --> MB
```

1. **Agent Runtime.** Memory Bank lives in an Agent Platform Agent Runtime (formerly Vertex AI
   Agent Engine). `get_agent_engine_id()` uses `AGENT_ENGINE_ID` or looks for a runtime named
   `agentic-ai-engineering-memory`. If none exists, it creates a bare runtime (no deployed
   code) with a Memory Bank config that pins the generation model (`DEFAULT_LLM_MODEL`) and the
   embedding model (`EMBEDDING_MODEL`). The same runtime also hosts the Vertex sessions.
2. **Memory service.** `MemoryBankHandler` wraps `VertexAiMemoryBankService` as a singleton.
   Initialisation is best-effort: if the runtime cannot be created, the app runs without memory.
3. **Runner.** `AgentTeamHandler` passes the service to the `Runner` as `memory_service`. The
   tool and callback contexts (`tool_context.search_memory`, `add_memory`,
   `add_events_to_memory`) reach Memory Bank through it.
4. **Scope.** Memories belong to an app and a user. The app name is `<agent_id>_app`, so
   `memory_agent_app` and `event_agent_app` keep separate memories. The user is
   `config.USER_ID` (a fixed demo user; a real application would use the signed-in user).

## Tools and callback

| Name | Kind | When it runs | Memory Bank API |
|---|---|---|---|
| `MemoryPreloadTool` | built-in `PreloadMemoryTool`, subclassed | automatically before every model call | similarity search with the user's message |
| `load_memory` | built-in function tool | when the model decides to search | similarity search with the model's query |
| `remember_fact` | own function tool | the user says "remember that ..." | `memories.create`: one fact, no extraction |
| `memorize_session` | own function tool | the user asks to save the conversation | `memories.generate`: the model extracts facts, the tool waits until done |
| `auto_save_to_memory` | `after_agent_callback` | after every turn, in the background | `memories.ingest_events`: this turn's events |

### Why a subclass of `PreloadMemoryTool`?

The built-in tool inserts the memories as the newest user message. After a tool call (e.g.
`memorize_session`) the model then answered that block as if a new conversation had started and
greeted the user again. `MemoryPreloadTool` instead:

- appends the memories to the **system instruction** as a `LONG-TERM MEMORY` block,
- searches **once per turn** (cached by `invocation_id`), not before every model call in the
  tool loop.

### Generate vs. create vs. ingest

- **Generate** (`memorize_session`): Memory Bank reads the whole session, extracts facts and
  consolidates them with existing ones (update, merge, delete contradictions). Slow, thorough.
- **Create** (`remember_fact`): stores exactly the sentence the model passes. Fast, no
  consolidation. The prompt asks for one short sentence in the third person.
- **Ingest** (`auto_save_to_memory`): sends only the events of the current turn; Memory Bank
  extracts facts asynchronously. The user does not wait for it. Switch it off with
  `MEMORY_AUTO_SAVE=FALSE`.

## Prompt rules

From [prompt.py](../app/agent_repo/memory_agent/prompt.py):

- Use the preloaded facts naturally; call `load_memory` before saying "I don't know".
- `remember_fact` for explicit requests, `memorize_session` for "save this conversation" or a
  goodbye after personal information. Small details need no tool: auto-save covers them.
- After a memory tool call, confirm briefly and continue; do not greet again.
- Never store passwords, API keys or other secrets.
- "What do you know about me?" → `load_memory` with a broad query; never invent memories.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `AGENT_ENGINE_ID` | empty | existing Agent Runtime; empty = find or create `agentic-ai-engineering-memory` |
| `MEMORY_BANK_LOCATION` | `GOOGLE_CLOUD_LOCATION` | region of the Agent Runtime |
| `EMBEDDING_MODEL` / `EMBEDDING_LOCATION` | `gemini-embedding-2` / `eu` | similarity search; applied only when the runtime is created |
| `MEMORY_AUTO_SAVE` | `TRUE` | ingest every turn in the background |
| `GOOGLE_GENAI_USE_ENTERPRISE` | `TRUE` | `FALSE` (Google AI API key backend) disables Agent Runtime and Memory Bank |

The service account needs `roles/aiplatform.user` (set by `scripts/setup_iam.sh`).

## Try it

```text
You: My name is Anna, I work as a data engineer and my favourite language is Rust.
You: Remember that I am preparing a talk about MCP for March.
     → remember_fact("The user is preparing a talk about MCP for March.")
UI:  New session
You: What do you know about me?
     → load_memory("user") → name, role, language, talk
```

The memory panel lists the stored facts (`GET /api/v1/memories?agent_id=memory_agent`). Facts
from auto-save and `memorize_session` appear after a few seconds, once Memory Bank has finished
extracting them.

## Shared with the event agent

`memory_tools(memorize=False)` returns the same preload, `load_memory` and `remember_fact`
tools for other agents. The [event agent](event_agent.md) uses them to remember the user's home
town and favourite categories, together with `auto_save_to_memory`.
