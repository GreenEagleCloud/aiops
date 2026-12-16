# Summarizer agent — tools, artifacts, state, RAG and an A2A critic

The summarizer is the agent with the most building blocks. It summarizes pasted texts,
uploaded files and web content, saves results as files, remembers summary preferences in the
session state and is followed by an external critic agent that reviews every summary via A2A.

| | |
|---|---|
| Code | [app/agent_repo/summarizer_agent/](../app/agent_repo/summarizer_agent/) |
| Web tools | [tools.py](../app/agent_repo/summarizer_agent/tools.py) |
| Artifact tools | [app/context/artifacts/artifact_tools.py](../app/context/artifacts/artifact_tools.py) |
| State tools and callback | [app/context/state/state_tools.py](../app/context/state/state_tools.py) |
| A2A client | [app/context/a2a/summary_critic.py](../app/context/a2a/summary_critic.py) |
| A2A server | [external_agents/summary_critic/](../external_agents/summary_critic/README.md), background in [a2a_overview.md](a2a_overview.md) |
| Evaluation | [evals/summarizer_agent/](../evals/README.md) |
| UI | agent **Summarizer** 📝, with the artifacts panel (`has_artifacts`) |

## Structure

```mermaid
flowchart TB
    subgraph P[summarizer_with_critic · SequentialAgent]
        S[summarizer_agent · LlmAgent] --> C[summary_critic · RemoteA2aAgent]
    end
    S --> W1[web_search_agent<br/>AgentTool · google_search]
    S --> W2[url_context_agent<br/>AgentTool · url_context]
    S --> W3[load_web_page<br/>function tool]
    S --> K[search_knowledge_base<br/>RAG]
    S --> M[Eventfrog McpToolset]
    S --> AR[load_artifacts · save_markdown_document · save_pdf_document]
    S --> ST[save_summary_preferences · show_session_state]
    C -- A2A JSON-RPC --> X[external critic :8010]
```

The registry entry `summarizer_agent` points to `summarizer_pipeline`: a `SequentialAgent` that
runs the summarizer and then the critic in the same session. If `SUMMARY_CRITIC_URL` is empty,
the pipeline is just the summarizer.

## Tools

| Group | Tools | What they show |
|---|---|---|
| Web | `web_search_agent`, `url_context_agent`, `load_web_page` | Gemini built-in tools (`google_search`, `url_context`) run server-side and cannot be mixed with function tools in one request, so each sits in its own sub-agent wrapped as `AgentTool`. `load_web_page` is a plain function tool that runs in the app process. |
| Files | `load_artifacts`, `save_markdown_document`, `save_pdf_document` | Artifact service: read uploaded files again, save results as versioned Markdown or PDF files |
| Knowledge | `search_knowledge_base` | the same RAG tool as the [knowledge agent](knowledge_agent.md) |
| Events | Eventfrog `McpToolset` | the same MCP server as the [event agent](event_agent.md) |
| State | `save_summary_preferences`, `show_session_state` | short-term memory with state scopes |

The web sub-agents use `ThinkingLevel.LOW`: they only fetch and condense, the main agent does
the summarizing.

## Artifacts

- **Uploads.** `SaveFilesAsArtifactsPlugin` (set on the `App` in
  [agent_team_app.py](../app/handlers/agent_team_app.py)) stores every uploaded file as a
  session artifact. `load_artifacts` brings files from earlier turns back into the context.
- **Results.** `save_markdown_document` and `save_pdf_document` call
  `tool_context.save_artifact`. Saving under the same name creates a new version; the prefix
  `user:` makes a file available in all sessions of the user.
- **Storage.** `GcsArtifactService` in `GOOGLE_CLOUD_STORAGE_BUCKET`; without a bucket an
  `InMemoryArtifactService` (lost on restart).

## Session state

| Key | Scope | Written by |
|---|---|---|
| `user:summary_preferences` | all sessions of the user | `save_summary_preferences` |
| `last_summary` | this session | `output_key="last_summary"` |
| `turn_count`, `user:turn_count`, `app:turn_count` | session, user, app | `track_turn` (`before_agent_callback`) |
| `temp:turn_started_at` | this invocation only | `track_turn` |

The instruction template `{user:summary_preferences?}` inserts the saved preferences into the
system prompt on every turn, so the agent applies them without a tool call.

## The A2A critic

`create_summary_critic()` returns a `RemoteA2aAgent`. It fetches the agent card at
`/.well-known/agent-card.json`, sends the new session events (request, tool results, summary)
with `message/send` and turns the reply back into ADK events. The critic scores the summary
from 1 to 5 on faithfulness, coverage, conciseness, structure and instruction following and
returns PASS or NEEDS IMPROVEMENT.

| Environment | `SUMMARY_CRITIC_URL` |
|---|---|
| Local | `http://localhost:8010` (child process or `docker compose`) |
| Cloud Run | `http://localhost:8010` (sidecar) |
| External (e.g. Hugging Face Space) | the Space URL, with `SUMMARY_CRITIC_API_KEY` as bearer token |

## Try it

```text
You: (upload a PDF) Summarize this in three bullet points.
You: From now on, always write summaries in English.   → save_summary_preferences
You: Save the summary as a PDF.                        → save_pdf_document → artifacts panel
You: Summarize https://modelcontextprotocol.io         → url_context_agent
You: What is stored in the session?                    → show_session_state
```

The eval set `evals/summarizer_agent/summarizer_basis.evalset.json` tests the summarizer with the
ADK eval framework; commands and metrics are in [evals/README.md](../evals/README.md).
