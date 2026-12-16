# Agents overview

The engine hosts six agents. The UI lists them from the registry in
[app/agent_repo/agent_registry.py](../app/agent_repo/agent_registry.py); each runs in its own
ADK `App` named `<agent_id>_app`, so sessions, state, artifacts and memories stay separate per
agent.

| UI | Agent ID | Kind | Main building blocks | Documentation |
|---|---|---|---|---|
| 👋 Welcome | `greeting_agent` | `LlmAgent` | system instruction, topic guardrail | [below](#greeting-agent) |
| 📝 Summarizer | `summarizer_agent` | `SequentialAgent` (summarizer → A2A critic) | built-in and function tools, `AgentTool`, artifacts, state, RAG, MCP, A2A | [summarizer_agent.md](summarizer_agent.md) |
| 🎟️ Events | `event_agent` | `LlmAgent` | MCP server via `McpToolset`, Memory Bank | [event_agent.md](event_agent.md) |
| 🧠 Memory | `memory_agent` | `LlmAgent` | Memory Bank: preload, search, create, generate, ingest | [memory_agent.md](memory_agent.md) |
| 📚 Knowledge | `knowledge_agent` | `LlmAgent` | RAG Engine corpus, grounded answers with sources | [knowledge_agent.md](knowledge_agent.md) |
| 🧭 Concept Team | `concept_team` | `Workflow` (dynamic) | researcher → concept architect ⇄ challenger, structured output, artifacts | [concept_team_plan.md](concept_team_plan.md) |

All agents use `gemini()` from [app/agent_repo/models.py](../app/agent_repo/models.py)
(`DEFAULT_LLM_MODEL` at `LLM_LOCATION`). How a turn flows through the `Runner` is described in
[adk_runner.md](adk_runner.md), the WebSocket protocol in
[backend_architecture.md](backend_architecture.md).

## Which context service does which agent use?

| Service | Summarizer | Events | Memory | Knowledge | Concept Team |
|---|---|---|---|---|---|
| Session and state | ✔ (`user:`, `app:`, `temp:` scopes) | ✔ | ✔ | ✔ | ✔ |
| Artifacts | ✔ uploads, Markdown, PDF | | | | ✔ HTML, PDF, Markdown |
| Memory Bank | | ✔ | ✔ | | |
| RAG Engine | ✔ | | | ✔ | ✔ (researcher) |
| MCP (Eventfrog) | ✔ | ✔ | | | |
| A2A (summary critic) | ✔ | | | | |
| Google Search | ✔ | | | | ✔ |

## UI panels

Optional flags in the registry switch on extra panels in the UI:

| Flag | Panel | Agents |
|---|---|---|
| `has_artifacts` | download saved files | Summarizer, Concept Team |
| `has_memory` | list Memory Bank facts | Events, Memory |
| `has_rag` | list, upload, import and delete corpus documents | Knowledge |
| `intro` | static greeting instead of asking the agent to introduce itself | Concept Team |

## Status bar: what the agents are doing

In addition, the UI has a status bar above the input box that shows, during a run, which agent
is working on what. It works for every agent without a registry flag. A multi-agent run like
the Concept Team can take minutes, and the status bar makes the progress visible instead of
leaving the user with a silent chat.

- **Header:** "<Agent> arbeitet" with a spinner and the elapsed time of the run.
- **One row per agent or role:** state (`waiting`, `working`, `done`, or `error` after an
  abort), what it is doing right now (e.g. "Google Search: «…»", "durchsucht die
  Wissensbasis: «…»") and its own working time.
- **End of the run:** the header switches to "Fertig" and the bar hides itself after a few
  seconds. After an error or a lost connection it stays visible with the reason.

The status updates come from the ADK events of the run
([app/handlers/activity.py](../app/handlers/activity.py), tested in
[tests/test_activity.py](../tests/test_activity.py)):

| Source | Example |
|---|---|
| **Inferred** from every event | a tool call marks the calling agent as `working`, with the tool and its arguments as detail; a final answer of a sub-agent marks it as `done` |
| **Explicit** from a workflow | the Concept Team announces in `event.custom_metadata["activity"]` which role works and which waits, with display names such as "Researcher" |

`AgentTeamHandler` sends each update to the browser as a WebSocket message
`{"type": "activity", "agent", "state", "detail", "label"}` (see
[backend_architecture.md](backend_architecture.md)); `chat.js` draws the rows. The texts
shown in the status bar are German, like the rest of the UI.

## Greeting agent

The default agent (`DEFAULT_AGENT_ID=greeting_agent`) and the simplest example: one `LlmAgent`
with an instruction and no tools ([app/agent_repo/greeting_agent/](../app/agent_repo/greeting_agent/)).

- Greets students in two or three sentences and points them to the README for the setup.
- Helps with setup and development questions and recommends preparation resources (ADK
  documentation, Berkeley Agentic AI MOOC) when asked.
- **Guardrail in the prompt:** it answers only these topics and politely declines everything
  else. This shows the simplest form of a guardrail: a constraint in the system instruction.

## Adding an agent

1. Create a sub-package under `app/agent_repo/` with `agent.py` (the agent) and `prompt.py`
   (the instruction), and export the agent in `__init__.py`.
2. Import it in `agent_registry.py` and add an entry with `agent`, `label`, `description`,
   `icon` and the UI flags it needs.
3. Tools that talk to a context service belong in `app/context/<service>/`, so several agents
   can share them (see `memory_tools()` or `create_event_toolset()`).
4. Add tests under `tests/` and, for LLM behaviour, an eval set under `evals/`.
5. Document the agent in `docs/<agent_id>.md` and link it in the table above.
