# The ADK Runner: how a turn is processed

Investigation for hands-on slide 133. Based on the source code of `google-adk` 2.15.1
(`.venv/lib/python3.15/site-packages/google/adk/runners.py`) and on how this engine
uses the runner ([app/handlers/agent_team_handler.py](../app/handlers/agent_team_handler.py)).

## What the runner does

The `Runner` connects an agent (or workflow) with the services it needs and executes
**one turn**: it takes the person's message, lets the agent work, stores every result
in the session and passes the events on to the caller as a stream.

| Dependency | In this engine |
|---|---|
| `app` (ADK `App` with `root_agent` and plugins) | `create_agent_app()` in [agent_team_app.py](../app/handlers/agent_team_app.py), plugin `SaveFilesAsArtifactsPlugin` |
| `session_service` | `VertexAiSessionService` on Cloud Run, otherwise `InMemorySessionService` ([session_handler.py](../app/handlers/session_handler.py)) |
| `artifact_service` | `GcsArtifactService` or `InMemoryArtifactService` ([artifact_service_handler.py](../app/context/artifacts/artifact_service_handler.py)) |
| `memory_service` | `VertexAiMemoryBankService`, if configured ([memory_bank_handler.py](../app/context/memory/memory_bank_handler.py)) |

```python
runner = Runner(app=agent_app, session_service=..., artifact_service=..., memory_service=...)
async for event in runner.run_async(user_id=USER_ID, session_id=session_id, new_message=content):
    ...
```

`run_async()` is an async generator; every `yield` delivers an `Event`. `run()` is a
synchronous wrapper around it that runs in its own thread.

## Two execution paths

`run_async()` chooses its path based on the root agent:

| Root | Path | Agents of this engine |
|---|---|---|
| `LlmAgent` (mode `chat` or `task`) | Node runtime: `_run_node_async()` → `workflow/_node_runner_utils.run_node_async()` | Welcome, Events, Memory, Knowledge, Summarizer without critic |
| `Workflow` (a `BaseNode`, but not a `BaseAgent`) | Node runtime as above | Concept Team |
| Any other `BaseAgent`, e.g. `SequentialAgent` | Classic path: `_run_with_trace()` → `_exec_with_plugin()` | Summarizer with A2A critic (`summarizer_with_critic`) |

Both paths perform the same steps. The node runtime is the newer implementation from
ADK 2.x; it adds checkpointing and resuming interrupted runs, e.g. for `ctx.run_node()`
in the Concept Team.

## Steps of a turn (classic path)

1. **Open telemetry:** `_instrumentation.record_invocation()` starts the `invoke_agent`
   span for the whole invocation. See [observability.md](observability.md).
2. **Load the session:** `_get_or_create_session()` loads the session from the
   `session_service`, with all previous events and the state.
3. **Build the InvocationContext:** `_setup_context_for_new_invocation()` creates an
   `InvocationContext` with a new `invocation_id`. It holds the session, the services,
   the plugin manager, the `RunConfig` and the active agent.
4. **Handle the message:** `_handle_new_message()`
   - calls `on_user_message_callback` of all plugins. Here `SaveFilesAsArtifactsPlugin`
     stores uploaded files (PDFs, images) as artifacts and replaces them in the message
     with a reference.
   - appends the message to the session as an event with `author="user"`.
5. **Choose the agent:** `_find_agent_to_run()` decides who answers. If a sub-agent took
   over in an earlier turn (`transfer_to_agent`), it continues; otherwise the root agent.
6. **Plugins before the run:** `run_before_run_callback()`. If a plugin already returns
   an answer, the turn ends here.
7. **Run the agent:** `agent.run_async(ctx)` produces events. For each event,
   `_process_and_append_event()`
   - calls the `on_event_callback` of the plugins,
   - calls `session_service.append_event()`, except for partial events
     (`partial=True`) while streaming. The event's `state_delta` and `artifact_delta`
     are applied to the session state at this point,
   - and passes the event on to the caller with `yield`.
8. **Finish:** `after_run_callback` of the plugins; optionally
   `_run_post_invocation_compaction()` compacts older events, if the app configures it.

## What happens inside the agent

An `LlmAgent` works in a loop (`flows/llm_flows/base_llm_flow.py`, `_run_one_step_async`):

1. **Build the request** (`_preprocess_async`): request processors assemble the
   instruction (with `{state}` placeholders), the conversation history from the events of
   the agent's own branch and the tool declarations; then the `before_model_callback` runs.
2. **Call the model** (`_call_llm_async`): one call to Gemini, span `generate_content`.
3. **Evaluate the response** (`_postprocess_async`): if the response contains function
   calls, `handle_function_calls_async` executes the tools (with `before_tool_callback` /
   `after_tool_callback`, span `execute_tool`) and creates an event with the
   `function_response`s.
4. **Repeat** until the model returns a response without a function call. That event is
   `is_final_response()`.

Tools write via `tool_context.state[...]` or `save_artifact()`. These changes end up in
the event as `state_delta` / `artifact_delta` and are stored in step 7.

## How the engine uses the event stream

`AgentTeamHandler.stream_agent_response()` evaluates every event:

- **Activity:** `activity_updates()` turns tool calls and final results of sub-agents
  into status updates for the progress panel of the UI.
- **Internal hand-offs:** structured outputs of sub-agents in a workflow (`event.output`
  as dict/list) are not shown as chat messages.
- **Text:** text events go to the UI as `partial` or `final`.
- **After the turn:** `_log_session()` reloads the session and logs the state and the
  events of the last turn ([session_inspector.py](../app/context/state/session_inspector.py)).

## Findings

- **One runner per connection and agent.** On connect, on an agent switch and on a new
  session, the handler builds a new `Runner`. The old one is not closed with
  `runner.close()`; open toolsets (e.g. MCP sessions) are only cleaned up by garbage
  collection.
- **`get_agent_response()` is unused** and calls the synchronous `runner.run()` from an
  `async` method. Anyone who wants to use it should switch to `run_async()`.
- **Fixed user.** All calls run with `config.USER_ID`. Several people would need a login
  and a `user_id` per person; the `user:` state keys and the Memory Bank depend on it too.

## Try it yourself

```bash
# Source code of the runner
less .venv/lib/python3.15/site-packages/google/adk/runners.py
# Run the summarizer in the developer UI (evals/ contains a root_agent package)
uv run adk web evals --port 8030
# Show the events of the current session in the engine (app runs on port 8000)
curl "http://localhost:8000/api/v1/session?agent_id=summarizer_agent"
```

In `adk web`, the "Events" tab shows the same stream, with request and response of every
model call.
