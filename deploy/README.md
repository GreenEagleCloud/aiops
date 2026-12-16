# Deployment to Cloud Run

This guide describes how to deploy the application to **Google Cloud Run**.

First complete the local setup from the [main README](../README.md):

- [1. Prerequisites](../README.md#1-prerequisites)
- [2. Google Cloud Setup](../README.md#2-google-cloud-setup): project, budget, login, Cloud Storage bucket and Agent Platform API
- [4. Project Setup](../README.md#4-project-setup)
- [5. Configure `.env`](../README.md#5-configure-env)
- [6. Run the Application locally](../README.md#6-run-the-application-locally)

## 1. Cloud Run deployment

### 1.1 Architecture

One Cloud Run instance contains three containers. The app is the **ingress container**; only it can be reached from outside. The MCP server of the events agent and the summary critic run next to it as **sidecars**. The containers of an instance share the network: the app reaches the sidecars via `localhost`, just like locally, and the sidecars scale automatically with the app.

```
Cloud Run instance (scales 0 … 3)
┌─────────────────────────────────────────────────────────┐
│  app (ingress, :8080)        ← HTTPS / WSS from outside │
│  FastAPI + ADK agents + chat UI                         │
│     │ localhost:8001/mcp          │ localhost:8010 (A2A)│
│     ▼                             ▼                     │
│  eventfrog-mcp (sidecar)      summary-critic (sidecar)  │
│  MCP tools of the events agent  reviews summaries       │
└──────────────┬───────────────────────────┬──────────────┘
               ▼                           ▼
   Agent Platform (Gemini, sessions,   Eventfrog API
   Memory Bank, RAG Engine),           (key from
   Cloud Storage (artifacts),          Secret Manager)
   Cloud Trace, Cloud Monitoring
```

| Container | Image from | Port | Purpose |
|---|---|---|---|
| `app` | `deploy/Dockerfile` | 8080 | FastAPI, ADK agents, chat UI |
| `eventfrog-mcp` | `mcp_servers/eventfrog/Dockerfile` | 8001 | MCP tools for the events agent |
| `summary-critic` | `external_agents/summary_critic/Dockerfile` | 8010 | A2A critic of the summarizer pipeline |

Cloud Run is stateless: instances start and stop at any time. The state therefore lives outside the containers:

- **VertexAiSessionService**: sessions in Agent Runtime (`europe-west3`); they survive restarts and scale-out
- **VertexAiMemoryBankService**: long-term memory (same Agent Runtime)
- **GcsArtifactService**: artifacts (concepts, PDFs) in Cloud Storage
- **Gemini** via the Agent Platform, endpoint `eu` (multi-region)

### 1.2 Key files

| File | Purpose |
|---|---|
| `deploy/Dockerfile` | Image of the app (multi-stage, dependencies pinned by `uv.lock`, runs as non-root) |
| `deploy/service.yaml` | Cloud Run service (Knative): containers, scaling, probes, environment |
| `deploy/cloudbuild.yaml` | Pipeline: build and push three images, deploy, make public, print the URL |
| `scripts/setup_iam.sh` | One-time setup: APIs, IAM roles, Artifact Registry, secret |
| `.gcloudignore` | What `gcloud builds submit` does not upload |
| `.dockerignore` | What does not go into the app image |

The app image does not contain the `dev` dependency group. The ADK evaluation therefore runs locally only.

### 1.3 One-time setup

Run once per project from the project directory (bash; on Windows use Git Bash):

```bash
gcloud config set project <PROJECT_ID>
EVENTFROG_API_KEY=<key> ./scripts/setup_iam.sh
```

The script

1. enables the APIs: Agent Platform, Cloud Storage, Cloud Run, Cloud Build, Artifact Registry, Cloud Logging, Secret Manager, Telemetry (Cloud Trace) and Cloud Monitoring,
2. grants the **runtime service account** (Compute Engine default account) the roles for Agent Platform, Cloud Storage, Logging, Secret Manager (`secretAccessor`), Cloud Trace (`cloudtrace.agent`) and Cloud Monitoring (`monitoring.metricWriter`),
3. grants the **Cloud Build service account** the roles for push, deploy and `actAs`,
4. creates the Artifact Registry repository `agentic-ai-engineering` in `europe-west3`,
5. creates the secret `eventfrog-api-key` (in `europe-west3`) or adds a new version.

The Eventfrog key (type "Public API: Read") is in `.env`. Without the secret the deploy fails, because `service.yaml` references it for the sidecar.

> **Note:** Newer projects run Cloud Build with the Compute Engine default account instead of `<PROJECT_NUMBER>@cloudbuild.gserviceaccount.com`. The build log shows which account a build used. If it is the Compute Engine account, pass it to the script: `CLOUDBUILD_SA=<PROJECT_NUMBER>-compute@developer.gserviceaccount.com`.

**Bucket:** `deploy/service.yaml` contains the placeholder `BUCKET_NAME`. Cloud Build replaces it with the substitution `_BUCKET` (default in `deploy/cloudbuild.yaml`). For a different bucket, change that default or pass `--substitutions=_BUCKET=<bucket>`.

### 1.4 Deploy with Cloud Build (recommended)

From the project directory:

```bash
gcloud builds submit --region=europe-west3 --config deploy/cloudbuild.yaml .
```

Cloud Build runs in Google Cloud; you don't need Docker locally. The pipeline

1. builds the three images in parallel and tags them with the build ID and `latest`,
2. pushes them to `europe-west3-docker.pkg.dev/<PROJECT_ID>/agentic-ai-engineering/`,
3. fills in project ID, bucket and build ID in `deploy/service.yaml` and deploys a new revision,
4. makes the service public (see [1.6](#16-public-access)),
5. prints the URL of the chat UI.

`gcloud builds submit` uploads your local files, including uncommitted changes. Everything listed in `.gcloudignore` (among others `.env`, `.venv`, tests, docs, PDFs) stays local.

### 1.5 Deploy manually (step by step)

This requires Docker (or Podman) locally.

**1. Log Docker in to Artifact Registry** (once):

```bash
gcloud auth configure-docker europe-west3-docker.pkg.dev
```

**2. Build and push the images**, with a unique tag per build:

```bash
REG=europe-west3-docker.pkg.dev/<PROJECT_ID>/agentic-ai-engineering
TAG=$(date +%Y%m%d-%H%M%S)
docker build -f deploy/Dockerfile -t $REG/agentic-ai-engineering:$TAG .
docker build -t $REG/eventfrog-mcp:$TAG mcp_servers/eventfrog
docker build -t $REG/summary-critic:$TAG external_agents/summary_critic
docker push $REG/agentic-ai-engineering:$TAG
docker push $REG/eventfrog-mcp:$TAG
docker push $REG/summary-critic:$TAG
```

**3. Deploy the service.** Write a filled-in copy of `service.yaml` so the file in the repo stays unchanged:

```bash
sed -e "s|PROJECT_ID|<PROJECT_ID>|g" -e "s|BUCKET_NAME|<BUCKET>|g" -e "s|:latest|:$TAG|g" \
  deploy/service.yaml > /tmp/service.yaml
gcloud run services replace /tmp/service.yaml --region europe-west3
```

The unique tag matters: with an unchanged `service.yaml` and `:latest`, Cloud Run sees no change and creates no new revision.

### 1.6 Public access

By default Cloud Run requires IAM authentication and answers everyone else with **403 Forbidden**. To make the chat UI reachable without login, `allUsers` gets the Cloud Run Invoker role (this disables the invoker IAM check):

```bash
gcloud run services add-iam-policy-binding agentic-ai-engineering \
  --region=europe-west3 \
  --member=allUsers \
  --role=roles/run.invoker
```

- **Cloud Build** (1.4) runs this on every deploy. Repeating it changes nothing.
- **Manual deploy** (1.5): run it once after the first deploy.

> **Note:** After this, anyone with the URL can use the agents, and the Gemini calls are billed to your project. `service.yaml` limits the service to 3 instances, and the budget alert from the [main README](../README.md#22-set-a-gcp-billing-limit) reports rising costs.

To make it private again, remove the binding and delete the `allow-public` step from `deploy/cloudbuild.yaml`; otherwise the next deploy adds it again:

```bash
gcloud run services remove-iam-policy-binding agentic-ai-engineering \
  --region=europe-west3 --member=allUsers --role=roles/run.invoker
```

### 1.7 Scaling

Cloud Run scales horizontally: when the running instances reach their `containerConcurrency`, another instance is added; when idle, instances are removed down to `minScale`. The sidecars scale with the app because they are part of every instance.

| Setting (`service.yaml`) | Value | Effect |
|---|---|---|
| `autoscaling.knative.dev/minScale` | `0` | Scales to zero and costs nothing when idle; the first request has a cold start. `1` keeps one instance warm. |
| `autoscaling.knative.dev/maxScale` | `3` | Cost cap and protection against overload |
| `containerConcurrency` | `80` | Concurrent requests (including open WebSockets) per instance. Higher = cheaper, lower = better latency. |
| `run.googleapis.com/cpu-throttling` | `true` | CPU only during requests (cheaper); an open WebSocket counts as a request |
| `run.googleapis.com/startup-cpu-boost` | `true` | Full CPU during startup, shorter cold start |
| `timeoutSeconds` | `900` | Time limit per request, and therefore per WebSocket connection (max. 3600) |

To change them permanently, edit the values in `deploy/service.yaml` and redeploy. For a quick test without a build:

```bash
# Keep one instance warm, at most 5
gcloud run services update agentic-ai-engineering --region=europe-west3 \
  --min-instances=1 --max-instances=5

# Fewer concurrent requests per instance → Cloud Run starts more instances earlier
gcloud run services update agentic-ai-engineering --region=europe-west3 --concurrency=20

# Show the revisions
gcloud run revisions list --service=agentic-ai-engineering --region=europe-west3
```

The next Cloud Build deploy restores the values from `service.yaml`.

### 1.8 Check the deployment and open the UI

The last build step prints the URL, or:

```bash
gcloud run services describe agentic-ai-engineering \
  --region=europe-west3 --format="value(status.url)"
```

The same FastAPI container serves the chat UI at `/`; no separate frontend deployment is needed. Over `https://` the WebSocket connects with `wss://` to the same host.

**With public access** (1.6, the default with Cloud Build), open the URL directly: `https://<SERVICE_URL>/`

**For a private service**, use the local proxy, which adds the IAM token:

```bash
gcloud run services proxy agentic-ai-engineering --region=europe-west3 --port=8080
```

Then open **http://localhost:8080**.

Logs of a single container:

```bash
gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="agentic-ai-engineering" AND labels.container_name="eventfrog-mcp"' --limit=20
```

More on logs, metrics, traces and audit logs: [docs/observability.md](../docs/observability.md).

### 1.9 Test locally like on Cloud Run

A Podman pod reproduces the Cloud Run instance: the containers share the network, and the app reaches the sidecars via `localhost`.

```bash
podman build -f deploy/Dockerfile -t agentic-ai-engineering .
podman build -t eventfrog-mcp mcp_servers/eventfrog
podman build -t summary-critic external_agents/summary_critic

podman pod create --name ge-pod -p 8091:8080
# Google login: Application Default Credentials (gcloud auth application-default login)
ADC="-v $HOME/.config/gcloud:/root/.config/gcloud:ro --user root"
podman run -d --pod ge-pod --env-file .env eventfrog-mcp
podman run -d --pod ge-pod $ADC -e GOOGLE_GENAI_USE_VERTEXAI=TRUE \
  -e GOOGLE_CLOUD_PROJECT=<PROJECT_ID> -e GOOGLE_CLOUD_LOCATION=eu summary-critic
podman run -d --pod ge-pod $ADC --env-file .env -e SESSION_BACKEND=IN_MEMORY \
  -e GOOGLE_APPLICATION_CREDENTIALS= agentic-ai-engineering
```

`--user root` is only needed for this test: the ADC file is readable only by your own user, and the images otherwise run as non-root (app: uid 10001, critic: uid 1000). On Cloud Run the credentials come from the service account, so no file is needed there. `GOOGLE_APPLICATION_CREDENTIALS=` clears the path from `.env`, which points to the host.

Then open **http://127.0.0.1:8091**; clean up with `podman pod rm -f ge-pod`.

### 1.10 Environment variables

**App (`app`), set in `deploy/service.yaml`:**

| Variable | Value | Meaning |
|---|---|---|
| `GOOGLE_CLOUD_PROJECT` | `PROJECT_ID` | Project ID; placeholder, replaced at deploy time |
| `GOOGLE_CLOUD_LOCATION` | `europe-west3` | Region for RAG Engine, sessions and Memory Bank |
| `GOOGLE_CLOUD_STORAGE_BUCKET` | `BUCKET_NAME` | Bucket for artifacts; placeholder, replaced by `_BUCKET` |
| `GOOGLE_GENAI_USE_ENTERPRISE` | `TRUE` | Gemini via the Agent Platform (no API key) |
| `LLM_LOCATION` | `eu` | Endpoint of the Gemini calls (multi-region, fewer 429s) |
| `SESSION_BACKEND` | `VERTEX` | Persistent sessions in Agent Runtime |
| `MEMORY_BANK_LOCATION` | `europe-west3` | Region of the Agent Runtime |
| `AGENT_ENGINE_ID` | *(empty)* | Empty: reuse or create the runtime `agentic-ai-engineering-memory` |
| `RAG_CORPUS` | *(empty)* | Empty: reuse or create the corpus with the app's display name |
| `DEFAULT_AGENT_ID` | `greeting_agent` | Agent on connect |
| `DEFAULT_LLM_MODEL` | `gemini-3.5-flash` | Gemini model of the agents |
| `CONCEPT_MAX_ROUNDS` | `3` | Maximum challenge rounds of the concept team |
| `CONCEPT_CHALLENGER_MODEL` | *(empty)* | Model of the challenger; empty = `DEFAULT_LLM_MODEL` |
| `EVENTS_MCP_URL` | `http://localhost:8001/mcp` | MCP sidecar of the events agent |
| `SUMMARY_CRITIC_URL` | `http://localhost:8010` | A2A sidecar of the summarizer |
| `LOG_LEVEL` | `INFO` | Minimum log level |
| `OTEL_ENABLED` | `true` | Export traces to Cloud Trace and metrics to Cloud Monitoring |
| `OTEL_TRACES_SAMPLER_RATIO` | `1.0` | Share of requests that get a trace |

**Sidecars:**

| Container | Variable | Value |
|---|---|---|
| `eventfrog-mcp` | `EVENTFROG_API_KEY` | Secret `eventfrog-api-key` (version `latest`) |
| `eventfrog-mcp` | `EVENTFROG_LANGUAGE`, `TZ` | `de`, `Europe/Zurich` |
| `summary-critic` | `GOOGLE_GENAI_USE_VERTEXAI`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` | `TRUE`, `PROJECT_ID`, `eu` |
| `summary-critic` | `CRITIC_MODEL` | `gemini-3.5-flash` |

The critic needs no `A2A_API_KEY`: as a sidecar it cannot be reached from outside.

**Not set**; the defaults from `app/config.py` and `app/telemetry.py` apply. To change one, add it to the `env:` list of the `app` container:

| Variable | Default | Meaning |
|---|---|---|
| `EMBEDDING_MODEL` | `gemini-embedding-2` | Embedding model of the Memory Bank |
| `EMBEDDING_LOCATION` | `eu` | Endpoint of the embedding model |
| `RAG_EMBEDDING_MODEL` | `text-embedding-005` | Embedding model used when creating the RAG corpus |
| `MEMORY_AUTO_SAVE` | `TRUE` | Save every turn of the memory/events agent in the background |
| `OTEL_METRICS_ENABLED` | `true` | `false` keeps the traces but turns off the metrics export |
