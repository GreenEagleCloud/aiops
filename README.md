# Agentic AI Engineering

This guide walks you through setting up a GCP account, the Google Cloud CLI, and the agentic AI application that we will extend throughout the lecture. Follow all steps in order. By the end you will have the application running locally — a greeting agent will be ready to answer your questions and help you prepare for the upcoming sessions.

## 1. Prerequisites

Install
- [Python 3.15.2](https://www.python.org/downloads/release/python-3152/)
  - **Windows:** check "Add Python to PATH" during installation, or set manually:
    - `PATH` — add `C:\Users\<YOU>\AppData\Local\Programs\Python\Python315\` and `...\Scripts\`
    - `PYTHONPATH` — (optional) path to your project root so imports resolve correctly
  - **macOS / Linux:** Python is typically available on `PATH` automatically after install
- Create a [Google Cloud Platform](https://console.cloud.google.com) account if you don't already have one
- Install [Google Cloud CLI](https://docs.cloud.google.com/sdk/docs/install-sdk) following the instructions in the link.

## 2. Google Cloud Setup

### 2.1 Create a GCP project

1. Go to [Google Cloud Console — New Project](https://console.cloud.google.com/projectcreate)
2. Enter a **Project name** (e.g. `agentic-ai-engineering`)
3. Select a **Billing account** (required for Gemini Enterprise Agent Platform and Cloud Run)
4. Click **Create** and wait for the project to be provisioned
5. Note your **Project ID** (shown below the project name) — you will need it in later steps

> **Tip:** The project ID is immutable and globally unique. It may differ from the project name.

### 2.2 Set a GCP billing limit

1. Open the [Google Cloud Console - Billing](https://console.cloud.google.com/billing)
2. Select the **billing account** linked to your project
3. In the left menu, click **Budgets & Alerts**
4. Click **Create Budget**
5. Choose:
   - **Scope:** Billing account or project
   - **Budget amount:** e.g. $50/month
6. Set **alert thresholds:** 50%, 90%, 100%

This will notify you by email when spending reaches each threshold.


### 2.3 Google Login & Authentication

Initialize gcloud and log in:

```bash
gcloud init
```

List authenticated accounts:

```bash
gcloud auth list
```

If necessary, switch to the correct account:

```bash
gcloud config set account <YOUR_ACCOUNT_EMAIL>
```

Verify the active project:

```bash
gcloud config get-value project
```

Set the active project, if necessary:

```bash
gcloud config set project <PROJECT_ID>
```

Log in and create Application Default Credentials (ADC):

```bash
gcloud auth application-default login
```

Set the ADC quota project, if a corresponding error message appears:

```bash
gcloud auth application-default set-quota-project <PROJECT_ID>
```

> **Note:** The ADC credentials file is saved at:
> - **Windows:** `%APPDATA%\gcloud\application_default_credentials.json`
> - **macOS / Linux:** `~/.config/gcloud/application_default_credentials.json`
>
> Add this path to your `.env` as `GOOGLE_APPLICATION_CREDENTIALS`.

More help: [gcloud CLI cheat sheet](https://docs.cloud.google.com/sdk/docs/cheatsheet)

### 2.4 Create a Cloud Storage bucket

Create a bucket to store agent artifacts:

```bash
gcloud storage buckets create gs://<BUCKET_NAME> \
  --project=<PROJECT_ID> \
  --location=europe-west3 \
  --uniform-bucket-level-access
```

Replace `<BUCKET_NAME>` with a globally unique name (e.g. `agentic-ai-eng-<PROJECT_ID>`), then set it in `.env`:

```env
GOOGLE_CLOUD_STORAGE_BUCKET=<BUCKET_NAME>
```

> **Note:** Bucket names are globally unique across all GCP projects. A common convention is to include your project ID in the name to avoid conflicts.

### 2.5 Enable the Gemini Enterprise Agent Platform API

Enable the [Gemini Enterprise Agent Platform API](https://console.cloud.google.com/apis/enableflow?apiid=aiplatform.googleapis.com) (formerly Vertex AI, service ID `aiplatform.googleapis.com`), or run:

```bash
gcloud services enable aiplatform.googleapis.com --project=<PROJECT_ID>
```


## 3. IDE Setup — VS Code (Recommended)

Install [Visual Studio Code](https://code.visualstudio.com/) and open the project folder.

### 3.1 Create the virtual environment and select the interpreter

VS Code can create the `.venv` and register the Python interpreter in one step — no terminal required:

1. Open the Command Palette: `Ctrl+Shift+P`
2. Type **Python: Create Environment** and press Enter
3. Select **Venv**
4. Select **Python 3.15.2** as the base interpreter
5. When asked which dependencies to install, tick **`pyproject.toml`** — VS Code will install all packages automatically

VS Code sets the new environment as the active interpreter immediately. You will see **('.venv': venv)** in the status bar at the bottom-left. New terminals opened inside VS Code will have the environment activated automatically.

> **Tip:** If the `.venv` already exists (e.g. created with `python -m venv .venv` in the terminal), skip the steps above. Use **Python: Select Interpreter** instead and choose the **('.venv': venv)** entry.

Activate the virtual environment:

**Windows (PowerShell):**
```powershell
& .\.venv\Scripts\Activate.ps1
```

**macOS / Linux (bash / zsh):**
```bash
source .venv/bin/activate
```

### 3.2 AI Coding Assistant — Claude Code in VS Code

[Claude Code](https://code.claude.com/docs/en/vs-code) is the agentic coding assistant we use throughout the lecture. It runs inside VS Code, reads the project, explains code, proposes changes as diffs, and runs commands. It is included with a Claude Pro subscription. You don't need an API key.

> **Note:** This guide covers VS Code only. If you use a different IDE, you are responsible for setting up Claude Code there yourself. The [Claude Code documentation](https://code.claude.com/docs) is a good starting point.

#### Subscribe to Claude Pro with monthly billing

1. Go to [claude.ai](https://claude.ai) and sign up or log in
2. Click your initials or name in the lower-left corner, then **Settings → Billing**
3. Click **Upgrade plan**, then **Get Pro plan**
4. Select the **monthly** billing period
5. Enter your payment details and click **Subscribe**

#### Install the VS Code extension

Requires **VS Code 1.94.0 or later** (check under **Help → About**).

1. Open the Extensions view: `Ctrl+Shift+X` (macOS: `Cmd+Shift+X`)
2. Search for **Claude Code** (publisher: Anthropic, ID `anthropic.claude-code`) and click **Install**
3. If the extension doesn't appear afterwards, run **Developer: Reload Window** from the Command Palette

#### Sign in with your Pro account

1. Open Claude Code: click the **Spark icon** in the editor toolbar (top-right, visible when a file is open) or in the Activity Bar (left). You can also click **✻ Claude Code** in the status bar (bottom-right).
2. Click **Sign in** and complete authorization in the browser using your Claude Pro account
3. Return to VS Code. The **Learn Claude Code** walkthrough appears, and you can reopen it later via **Claude Code: Open Walkthrough**.

See [section 7](#7-working-with-claude-code) for how to use Claude Code.

## 4. Project Setup

With the `.venv` activated (section 3.1), install [uv](https://docs.astral.sh/uv/) into it. You don't need a global uv installation:

```bash
pip install uv
```

Install dependencies and set up the project:

```bash
uv lock
uv sync
uv pip install -e .
```

`uv sync` also installs the `dev` dependency group: pytest and the ADK evaluation tools. The Cloud Run image doesn't include them.

## 5. Configure `.env`

Copy the example and fill in your values:

```bash
cp .env.example .env
```

Required variables:

- `GOOGLE_APPLICATION_CREDENTIALS` — path to your ADC credentials file
- `GOOGLE_CLOUD_PROJECT` — your GCP project ID
- `GOOGLE_CLOUD_STORAGE_BUCKET` — your Cloud Storage bucket name

## 6. Run the Application locally

```bash
uv run python agentic_ai_main.py
```

The application will be available at **http://localhost:8000**. The chat interface is served at the root path `/`.

This command also starts the app's local dependencies as child processes, no Docker needed (`app/local_services.py`):

| Service | Port | Needed by | Log |
|---|---|---|---|
| Eventfrog MCP server | 8001 | Events agent (its tools); requires `EVENTFROG_API_KEY` in `.env` | `logs/eventfrog-mcp.log` |
| Summary critic (A2A) | 8010 | Summarizer pipeline (external critic) | `logs/summary-critic.log` |

A service is skipped if its URL in `.env` (`EVENTS_MCP_URL`, `SUMMARY_CRITIC_URL`) points to another host, or if its port is already in use (for example when you run it with `docker compose up -d`). They stop together with the app. Set `START_LOCAL_SERVICES=false` to start only the app.

The server reloads when files in `app/` change. A reload ends runs that are still in progress, such as a concept team run, so avoid editing code while a long run is going.

When you open the chat, the **greeting agent** welcomes you. It is the default agent: a teaching assistant for this lecture. Ask it for help with setting up and running the project, or for resources to prepare for the upcoming sessions.

## 7. Working with Claude Code

### 7.1 Chat with Claude Code

You work with Claude Code through its chat panel:

1. Open the panel (Spark icon or **✻ Claude Code** in the status bar) and type your request in the prompt box at the bottom, e.g. *"Explain how the greeting agent is wired into the FastAPI app"*
2. Press `Enter` to send and `Shift+Enter` for a new line
3. Claude answers in the chat. When it wants to edit a file or run a command, it shows the change in the chat and asks for your approval, depending on the permission mode.

Useful chat features:

- **Context:** Claude automatically sees the open file and any code you have selected in the editor. You can paste images from the clipboard into the prompt box and drag in files while holding `Shift`.
- **Several chats:** each conversation keeps its own history. Use **Open in New Tab** from the Command Palette to work on several tasks in parallel.
- **Session history:** click the **Session history** button at the top of the panel to search, resume, rename or archive earlier chats
- **Slash commands:** type `/` in the prompt box for the command menu, e.g. `/model` to switch the model, `/plan` to plan before editing, `/compact` to free up context in long chats, and `/usage` to check how much of your Pro limit you have used

### 7.2 Using Claude Code in this project

- **Reference files** with `@`, e.g. `@app/agent_repo/greeting_agent/agent.py` or `@app/` for a folder. Press `Alt+K` (macOS: `Option+K`) to insert the current selection with line numbers.
- **Permission modes** (bottom of the prompt box): **Manual** asks before every edit and command. This is a good starting point because you review each change as a side-by-side diff. **Plan** proposes a plan first and waits for your approval.
- **Shortcuts:** `Ctrl+Esc` (macOS: `Cmd+Esc`) toggles focus between the editor and Claude. `Ctrl+Shift+Esc` (macOS: `Cmd+Shift+Esc`) opens Claude in a new tab.
- **Troubleshooting:** run **Claude Code: Show Logs** from the Command Palette.

> **Note:** The extension doesn't add the `claude` command to your terminal. To use Claude Code in the integrated terminal as well, install the [standalone CLI](https://code.claude.com/docs/en/setup).

### 7.3 How the engine works

| Document | Topic |
|---|---|
| [docs/agents_overview.md](docs/agents_overview.md) | The six agents, which context services they use, the status bar in the UI, how to add an agent |
| [docs/summarizer_agent.md](docs/summarizer_agent.md) | Summarizer: web tools, artifacts, session state, RAG, MCP and the A2A critic |
| [docs/event_agent.md](docs/event_agent.md) | Event agent: tools from the Eventfrog MCP server, home town in Memory Bank |
| [docs/memory_agent.md](docs/memory_agent.md) | Memory agent: long-term memory with Vertex AI Memory Bank |
| [docs/knowledge_agent.md](docs/knowledge_agent.md) | Knowledge agent: RAG Engine corpus, grounded answers with sources |
| [docs/concept_team_plan.md](docs/concept_team_plan.md) | Concept Team: dynamic workflow researcher → concept architect ⇄ challenger |
| [docs/a2a_overview.md](docs/a2a_overview.md) | The A2A protocol and the `a2a-sdk` library |
| [docs/adk_runner.md](docs/adk_runner.md) | How the ADK `Runner` processes a turn: sessions, plugins, events, the LLM loop |
| [docs/backend_architecture.md](docs/backend_architecture.md) | FastAPI backend, REST endpoints and the WebSocket protocol between UI and agents |
| [docs/observability.md](docs/observability.md) | Logging, metrics, tracing and audit logs in GCP; OpenTelemetry setup |
| [deploy/README.md](deploy/README.md) | Deployment to Cloud Run with sidecars |
| [evals/README.md](evals/README.md) | Agent evaluation with the ADK eval framework |

## 8. Clean up: remove all cost-relevant resources

When you no longer need the cloud resources, for example after the course or after testing a deployment, remove everything that is billed. The APIs, IAM roles and the budget alert can stay: they cost nothing.

### 8.1 What costs money

| Resource | Created by | Contains |
|---|---|---|
| Cloud Run service `agentic-ai-engineering` | `deploy/cloudbuild.yaml` | the deployed app |
| Artifact Registry repository `agentic-ai-engineering` | `scripts/setup_iam.sh` | container images of every build |
| Secret `eventfrog-api-key` | `scripts/setup_iam.sh` | Eventfrog API key (it stays in your `.env`) |
| Bucket `<PROJECT_ID>_cloudbuild` | `gcloud builds submit` | uploaded build sources |
| Bucket `<BUCKET_NAME>` | [2.4](#24-create-a-cloud-storage-bucket) | agent artifacts (concepts, PDFs, summaries) |
| Agent Runtime `agentic-ai-engineering-memory` | the app, on first start | sessions and Memory Bank memories |
| RAG corpus `agentic-ai-engineering-rag` and the RAG Engine database (RagManagedDb) | the app or `scripts/seed_rag_corpus.py` | knowledge base documents |

> **Note:** The RagManagedDb is a Spanner instance provisioned for the whole project. It is billed even when no corpus exists, as long as the RAG Engine tier is `basic` or `scaled`. Deleting the corpus alone does not stop that cost; step 7 below also sets the tier to `unprovisioned`.

### 8.2 Remove everything

The last two steps delete your data (artifacts, sessions, memories) for good.

**1. Stop the app first**, locally and on Cloud Run. A running app re-creates the Agent Runtime and the RAG corpus on its next request.

**2. Set the variables** used by the commands below:

```bash
PROJECT_ID=$(gcloud config get-value project)
REGION=europe-west3
BUCKET=<BUCKET_NAME>          # GOOGLE_CLOUD_STORAGE_BUCKET from .env
```

**3. Delete the Cloud Run service:**

```bash
gcloud run services delete agentic-ai-engineering --region=$REGION --quiet
```

**4. Delete the container images and the secret:**

```bash
gcloud artifacts repositories delete agentic-ai-engineering --location=$REGION --quiet
gcloud secrets delete eventfrog-api-key --quiet
```

**5. Delete the uploaded build sources:**

```bash
gcloud storage rm -r gs://${PROJECT_ID}_cloudbuild
```

**6. Delete the RAG corpus and the RAG Engine database.** The script asks before it deletes anything:

```bash
uv run python scripts/seed_rag_corpus.py --delete-corpus
```

**7. Delete the Agent Runtime with its sessions and memories.** List the runtimes and note the numeric ID at the end of `name` of the one with `displayName` `agentic-ai-engineering-memory`:

```bash
TOKEN=$(gcloud auth print-access-token)
curl -s -H "Authorization: Bearer $TOKEN" \
  "https://$REGION-aiplatform.googleapis.com/v1/projects/$PROJECT_ID/locations/$REGION/reasoningEngines" \
  | grep -E '"(name|displayName)"'
```

Then delete it. `force=true` also deletes its sessions and memories:

```bash
ENGINE_ID=<ID>
curl -s -X DELETE -H "Authorization: Bearer $TOKEN" \
  "https://$REGION-aiplatform.googleapis.com/v1/projects/$PROJECT_ID/locations/$REGION/reasoningEngines/$ENGINE_ID?force=true"
```

**8. Delete the artifact bucket:**

```bash
gcloud storage rm -r gs://$BUCKET
```

### 8.3 Check that nothing is left

Each command should print nothing, except the last one, which should print `RAG corpora: 0` and the tier `unprovisioned`:

```bash
gcloud run services list --region=$REGION
gcloud artifacts repositories list
gcloud secrets list
gcloud storage buckets list --format="value(name)"
curl -s -H "Authorization: Bearer $(gcloud auth print-access-token)" \
  "https://$REGION-aiplatform.googleapis.com/v1/projects/$PROJECT_ID/locations/$REGION/reasoningEngines" \
  | grep '"name"'
uv run python -c "
import agentplatform; from agentplatform import types
from app.context.rag.rag_engine_handler import managed_db_tier
rag = agentplatform.Client(project='$PROJECT_ID', location='$REGION').rag
print('RAG corpora:', len(rag.list_corpora(config=types.ListRagCorporaConfig()).rag_corpora or []))
print('Tier:', managed_db_tier(rag.get_config().rag_managed_db_config))
"
```

### 8.4 Set everything up again

| To use again | Do this |
|---|---|
| Artifacts | Create a bucket ([2.4](#24-create-a-cloud-storage-bucket)) and set `GOOGLE_CLOUD_STORAGE_BUCKET` in `.env`. Without it, saving artifacts fails. |
| Sessions and memories | Nothing to do: the app creates a new, empty Agent Runtime on its next start. |
| Knowledge base (RAG) | Set the RAG Engine tier back to `basic` (command below), then upload the documents with `uv run python scripts/seed_rag_corpus.py`. Until then, the knowledge agent reports that the knowledge base is not available. |
| Cloud Run | Run `scripts/setup_iam.sh` (re-creates the repository and the secret), then deploy, see [deploy/README.md](deploy/README.md). |

Set the RAG Engine tier back to `basic` (the database is billed again from now on):

```bash
uv run python -c "
import agentplatform; from agentplatform import types
from app import config
rag = agentplatform.Client(project=config.GOOGLE_CLOUD_PROJECT, location=config.GOOGLE_CLOUD_LOCATION).rag
rag.update_config(updated_config=types.RagEngineConfig(
    name=f'projects/{config.GOOGLE_CLOUD_PROJECT}/locations/{config.GOOGLE_CLOUD_LOCATION}/ragEngineConfig',
    rag_managed_db_config=types.RagManagedDbConfig(basic=types.RagManagedDbConfigBasic())))
print(rag.get_config().rag_managed_db_config)
"
```
