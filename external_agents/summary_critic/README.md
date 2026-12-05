---
title: Summary Critic (A2A)
emoji: 🧐
colorFrom: indigo
colorTo: green
sdk: docker
app_port: 8010
pinned: false
short_description: External A2A agent that evaluates summaries
---

# Summary critic — external A2A agent

An independent evaluation agent for the summarizer of the *Agentic AI Engineering* app.
It is built with Google ADK and exposed with the **A2A protocol** (`to_a2a`), so any
A2A client can call it — here the app's summarizer pipeline via `RemoteA2aAgent`.

It scores a summary 1–5 on faithfulness, coverage, conciseness, structure and
instruction following, lists concrete issues (quoting the problematic sentence) and
returns PASS / NEEDS IMPROVEMENT.

| Endpoint | |
|---|---|
| `GET /.well-known/agent-card.json` | agent card (public) |
| `POST /` | A2A JSON-RPC (`message/send`, `message/stream`, `tasks/get`, ...) — needs `Authorization: Bearer <A2A_API_KEY>` if that key is set |

## Configuration (environment)

| Variable | |
|---|---|
| `GOOGLE_API_KEY` + `GOOGLE_GENAI_USE_VERTEXAI=FALSE` | Gemini API (Hugging Face) |
| or `GOOGLE_GENAI_USE_VERTEXAI=TRUE`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` | Vertex AI (local with gcloud ADC, Cloud Run) |
| `CRITIC_MODEL` | default `gemini-3.5-flash` |
| `A2A_API_KEY` | optional shared secret for the JSON-RPC endpoint |
| `A2A_PUBLIC_HOST` / `A2A_PUBLIC_PORT` / `A2A_PUBLIC_PROTOCOL` | URL advertised in the agent card (auto on Hugging Face via `SPACE_HOST`) |

## Run locally

```bash
# from the repo root, with the project's .env (Vertex AI)
docker compose up -d --build summary-critic        # → http://localhost:8010
curl -s localhost:8010/.well-known/agent-card.json

# or without Docker
cd external_agents/summary_critic && uv run --project ../.. uvicorn critic_agent:app --port 8010
```

## Deploy to Hugging Face Spaces

```bash
export HF_TOKEN=hf_...            # token with write access (huggingface.co/settings/tokens)
export GOOGLE_API_KEY=...         # Gemini API key (aistudio.google.com/apikey)
uv run --with huggingface_hub python external_agents/summary_critic/deploy_hf.py \
    --space <hf-user>/summary-critic
```

The script creates the Docker Space, stores `GOOGLE_API_KEY` and a generated
`A2A_API_KEY` as Space secrets, uploads this folder and prints the two lines for the
app's `.env`:

```
SUMMARY_CRITIC_URL=https://<hf-user>-summary-critic.hf.space
SUMMARY_CRITIC_API_KEY=<generated>
```

Free Spaces sleep after inactivity; the first call after a pause can take ~30–60 s
(the client timeout is 120 s).

## Use from the app

`app/context/a2a/summary_critic.py` creates the `RemoteA2aAgent`;
`app/agent_repo/summarizer_agent/agent.py` runs it after the summarizer in a
`SequentialAgent`. Set `SUMMARY_CRITIC_URL=` (empty) to disable it.
