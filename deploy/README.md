# Deployment auf Cloud Run

Diese Anleitung beschreibt das Deployment der Anwendung auf **Google Cloud Run**.

Zuerst die lokale Einrichtung aus dem [Haupt-README](../README.md) abschliessen:

- [1. Prerequisites](../README.md#1-prerequisites)
- [2. Google Cloud Setup](../README.md#2-google-cloud-setup): Projekt, Budget, Login, Cloud-Storage-Bucket und Agent Platform API
- [4. Project Setup](../README.md#4-project-setup)
- [5. Configure `.env`](../README.md#5-configure-env)
- [6. Run the Application locally](../README.md#6-run-the-application-locally)

## 1. Cloud-Run-Deployment

### 1.1 Architektur

Eine Cloud-Run-Instanz enthält drei Container. Die App ist der **Ingress-Container**, nur sie ist von aussen erreichbar. Der MCP-Server des Event-Agenten und der Summary-Critic laufen als **Sidecars** daneben. Die Container einer Instanz teilen sich das Netzwerk: Die App erreicht die Sidecars wie lokal über `localhost`, und die Sidecars skalieren automatisch mit.

```
Cloud-Run-Instanz (skaliert 0 … 3)
┌─────────────────────────────────────────────────────────┐
│  app (Ingress, :8080)         ← HTTPS / WSS von aussen  │
│  FastAPI + ADK-Agenten + Chat-UI                        │
│     │ localhost:8001/mcp          │ localhost:8010 (A2A)│
│     ▼                             ▼                     │
│  eventfrog-mcp (Sidecar)      summary-critic (Sidecar)  │
│  MCP-Tools des Event-Agenten  bewertet Zusammenfassungen│
└──────────────┬───────────────────────────┬──────────────┘
               ▼                           ▼
   Agent Platform (Gemini, Sessions,   Eventfrog API
   Memory Bank, RAG Engine),           (Schlüssel aus
   Cloud Storage (Artefakte),          Secret Manager)
   Cloud Trace
```

| Container | Image aus | Port | Aufgabe |
|---|---|---|---|
| `app` | `deploy/Dockerfile` | 8080 | FastAPI, ADK-Agenten, Chat-UI |
| `eventfrog-mcp` | `mcp_servers/eventfrog/Dockerfile` | 8001 | MCP-Tools für den Event-Agenten |
| `summary-critic` | `external_agents/summary_critic/Dockerfile` | 8010 | A2A-Kritiker der Summarizer-Pipeline |

Cloud Run ist zustandslos: Instanzen starten und stoppen jederzeit. Der Zustand liegt deshalb ausserhalb der Container:

- **VertexAiSessionService**: Sessions in Agent Runtime (`europe-west3`), überstehen Neustarts und Scale-out
- **VertexAiMemoryBankService**: Langzeitgedächtnis (gleiche Agent Runtime)
- **GcsArtifactService**: Artefakte (Konzepte, PDFs) in Cloud Storage
- **Gemini** über die Agent Platform, Endpunkt `eu` (Multi-Region)

### 1.2 Wichtige Dateien

| Datei | Zweck |
|---|---|
| `deploy/Dockerfile` | Image der App (mehrstufig, Abhängigkeiten exakt aus `uv.lock`, läuft ohne root) |
| `deploy/service.yaml` | Cloud-Run-Dienst (Knative): Container, Skalierung, Probes, Umgebung |
| `deploy/cloudbuild.yaml` | Pipeline: drei Images bauen und pushen, deployen, freigeben, URL ausgeben |
| `scripts/setup_iam.sh` | Einmaliges Setup: APIs, IAM-Rollen, Artifact Registry, Secret |
| `.gcloudignore` | Was `gcloud builds submit` nicht hochlädt |
| `.dockerignore` | Was nicht ins App-Image kommt |

Das App-Image enthält die `dev`-Gruppe nicht. Die ADK-Evaluation läuft deshalb nur lokal.

### 1.3 Einmaliges Setup

Einmal pro Projekt aus dem Projektverzeichnis ausführen (bash; unter Windows Git Bash):

```bash
gcloud config set project <PROJECT_ID>
EVENTFROG_API_KEY=<schlüssel> ./scripts/setup_iam.sh
```

Das Skript

1. aktiviert die APIs: Agent Platform, Cloud Storage, Cloud Run, Cloud Build, Artifact Registry, Cloud Logging, Secret Manager und Telemetry (Cloud Trace),
2. gibt dem **Laufzeit-Service-Account** (Compute-Engine-Standardkonto) die Rollen für Agent Platform, Cloud Storage, Logging, Secret Manager (`secretAccessor`) und Cloud Trace (`cloudtrace.agent`),
3. gibt dem **Cloud-Build-Service-Account** die Rollen für Push, Deploy und `actAs`,
4. legt das Artifact-Registry-Repository `agentic-ai-engineering` in `europe-west3` an,
5. legt das Secret `eventfrog-api-key` an (in `europe-west3`) oder ergänzt eine neue Version.

Den Eventfrog-Schlüssel (Typ «Public API: Read») findet man in `.env`. Ohne das Secret schlägt der Deploy fehl, weil `service.yaml` es für den Sidecar referenziert.

> **Hinweis:** Neuere Projekte führen Cloud Build mit dem Compute-Engine-Standardkonto aus statt mit `<PROJECT_NUMBER>@cloudbuild.gserviceaccount.com`. Welches Konto ein Build verwendet hat, steht im Build-Log. Ist es das Compute-Engine-Konto, dieses dem Skript mitgeben: `CLOUDBUILD_SA=<PROJECT_NUMBER>-compute@developer.gserviceaccount.com`.

**Bucket:** `deploy/service.yaml` enthält den Platzhalter `BUCKET_NAME`. Cloud Build ersetzt ihn durch die Substitution `_BUCKET` (Standard in `deploy/cloudbuild.yaml`). Bei einem anderen Bucket diesen Standard anpassen oder beim Aufruf `--substitutions=_BUCKET=<bucket>` mitgeben.

### 1.4 Deploy mit Cloud Build (empfohlen)

Aus dem Projektverzeichnis:

```bash
gcloud builds submit --region=europe-west3 --config deploy/cloudbuild.yaml .
```

Cloud Build läuft in Google Cloud, lokal braucht es kein Docker. Die Pipeline:

1. baut die drei Images parallel und taggt sie mit der Build-ID und `latest`,
2. pusht sie nach `europe-west3-docker.pkg.dev/<PROJECT_ID>/agentic-ai-engineering/`,
3. setzt Projekt-ID, Bucket und Build-ID in `deploy/service.yaml` ein und deployt eine neue Revision,
4. gibt den Dienst öffentlich frei (siehe [1.6](#16-öffentlicher-zugang)),
5. gibt die URL der Chat-UI aus.

`gcloud builds submit` lädt die lokalen Dateien hoch, auch nicht committete Änderungen. Was in `.gcloudignore` steht (unter anderem `.env`, `.venv`, Tests, Doku, PDFs), bleibt lokal.

### 1.5 Manuell deployen (Schritt für Schritt)

Dafür braucht es lokal Docker (oder Podman).

**1. Docker für die Artifact Registry anmelden** (einmal):

```bash
gcloud auth configure-docker europe-west3-docker.pkg.dev
```

**2. Images bauen und pushen**, mit einem eindeutigen Tag pro Build:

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

**3. Dienst deployen.** Eine ausgefüllte Kopie von `service.yaml` schreiben, damit die Datei im Repo unverändert bleibt:

```bash
sed -e "s|PROJECT_ID|<PROJECT_ID>|g" -e "s|BUCKET_NAME|<BUCKET>|g" -e "s|:latest|:$TAG|g" \
  deploy/service.yaml > /tmp/service.yaml
gcloud run services replace /tmp/service.yaml --region europe-west3
```

Der eindeutige Tag ist wichtig: Mit unveränderter `service.yaml` und `:latest` sieht Cloud Run keine Änderung und erzeugt keine neue Revision.

### 1.6 Öffentlicher Zugang

Standardmässig verlangt Cloud Run eine IAM-Authentifizierung und antwortet allen anderen mit **403 Forbidden**. Damit die Chat-UI ohne Login erreichbar ist, bekommt `allUsers` die Rolle Cloud Run Invoker (Invoker-IAM-Prüfung abschalten):

```bash
gcloud run services add-iam-policy-binding agentic-ai-engineering \
  --region=europe-west3 \
  --member=allUsers \
  --role=roles/run.invoker
```

- **Cloud Build** (1.4) führt das bei jedem Deploy aus. Wiederholen ändert nichts.
- **Manueller Deploy** (1.5): nach dem ersten Deploy einmal ausführen.

> **Hinweis:** Danach kann jede Person mit der URL die Agenten nutzen, und die Gemini-Aufrufe gehen auf Kosten des Projekts. `service.yaml` begrenzt den Dienst auf 3 Instanzen, und der Budget-Alarm aus dem [Haupt-README](../README.md#22-set-a-gcp-billing-limit) meldet steigende Kosten.

Wieder privat machen: Bindung entfernen und Schritt `allow-public` aus `deploy/cloudbuild.yaml` löschen, sonst setzt der nächste Deploy sie wieder:

```bash
gcloud run services remove-iam-policy-binding agentic-ai-engineering \
  --region=europe-west3 --member=allUsers --role=roles/run.invoker
```

### 1.7 Skalieren

Cloud Run skaliert horizontal: Erreichen die laufenden Instanzen ihre `containerConcurrency`, kommt eine Instanz hinzu; im Leerlauf werden Instanzen bis auf `minScale` entfernt. Die Sidecars skalieren mit, weil sie Teil jeder Instanz sind.

| Einstellung (`service.yaml`) | Wert | Wirkung |
|---|---|---|
| `autoscaling.knative.dev/minScale` | `0` | Skaliert auf null, kostet im Leerlauf nichts; erste Anfrage mit Kaltstart. `1` hält eine Instanz warm. |
| `autoscaling.knative.dev/maxScale` | `3` | Kostendeckel und Schutz gegen Überlast |
| `containerConcurrency` | `80` | Gleichzeitige Anfragen (inkl. offener WebSockets) pro Instanz. Höher = günstiger, tiefer = bessere Latenz. |
| `run.googleapis.com/cpu-throttling` | `true` | CPU nur während Anfragen (günstiger); ein offener WebSocket zählt als Anfrage |
| `run.googleapis.com/startup-cpu-boost` | `true` | Volle CPU beim Start, kürzerer Kaltstart |
| `timeoutSeconds` | `900` | Zeitlimit pro Anfrage, also auch pro WebSocket-Verbindung (max. 3600) |

Dauerhaft ändern: Werte in `deploy/service.yaml` anpassen und neu deployen. Für einen schnellen Test ohne Build:

```bash
# Eine Instanz warm halten, höchstens 5
gcloud run services update agentic-ai-engineering --region=europe-west3 \
  --min-instances=1 --max-instances=5

# Weniger gleichzeitige Anfragen pro Instanz → Cloud Run startet früher weitere Instanzen
gcloud run services update agentic-ai-engineering --region=europe-west3 --concurrency=20

# Laufende Instanzen und Revisionen ansehen
gcloud run revisions list --service=agentic-ai-engineering --region=europe-west3
```

Der nächste Cloud-Build-Deploy setzt wieder die Werte aus `service.yaml`.

### 1.8 Deployment prüfen und UI öffnen

Die URL gibt der letzte Build-Schritt aus, oder:

```bash
gcloud run services describe agentic-ai-engineering \
  --region=europe-west3 --format="value(status.url)"
```

Die Chat-UI liefert derselbe FastAPI-Container unter `/` aus, ein eigenes Frontend-Deployment braucht es nicht. Über `https://` verbindet sich der WebSocket mit `wss://` zum selben Host.

**Mit öffentlichem Zugang** (1.6, Standard mit Cloud Build) die URL direkt öffnen: `https://<SERVICE_URL>/`

**Bei privatem Dienst** über den lokalen Proxy, der das IAM-Token mitschickt:

```bash
gcloud run services proxy agentic-ai-engineering --region=europe-west3 --port=8080
```

Dann **http://localhost:8080** öffnen.

Logs der einzelnen Container:

```bash
gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="agentic-ai-engineering" AND labels.container_name="eventfrog-mcp"' --limit=20
```

### 1.9 Lokal wie auf Cloud Run testen

Ein Podman-Pod bildet die Cloud-Run-Instanz nach: Die Container teilen sich das Netzwerk, die App erreicht die Sidecars über `localhost`.

```bash
podman build -f deploy/Dockerfile -t agentic-ai-engineering .
podman build -t eventfrog-mcp mcp_servers/eventfrog
podman build -t summary-critic external_agents/summary_critic

podman pod create --name ge-pod -p 8091:8080
# Google-Anmeldung: Application Default Credentials (gcloud auth application-default login)
ADC="-v $HOME/.config/gcloud:/root/.config/gcloud:ro --user root"
podman run -d --pod ge-pod --env-file .env eventfrog-mcp
podman run -d --pod ge-pod $ADC -e GOOGLE_GENAI_USE_VERTEXAI=TRUE \
  -e GOOGLE_CLOUD_PROJECT=<PROJECT_ID> -e GOOGLE_CLOUD_LOCATION=eu summary-critic
podman run -d --pod ge-pod $ADC --env-file .env -e SESSION_BACKEND=IN_MEMORY \
  -e GOOGLE_APPLICATION_CREDENTIALS= agentic-ai-engineering
```

`--user root` ist nur für diesen Test nötig: Die ADC-Datei ist nur für den eigenen Benutzer lesbar, die Images laufen sonst ohne root (App: uid 10001, Critic: uid 1000). Auf Cloud Run kommt die Anmeldung vom Service-Account, dort braucht es keine Datei. `GOOGLE_APPLICATION_CREDENTIALS=` leert den Pfad aus `.env`, der auf den Host zeigt.

Danach **http://127.0.0.1:8091** öffnen; aufräumen mit `podman pod rm -f ge-pod`.

### 1.10 Umgebungsvariablen

**App (`app`), gesetzt in `deploy/service.yaml`:**

| Variable | Wert | Bedeutung |
|---|---|---|
| `GOOGLE_CLOUD_PROJECT` | `PROJECT_ID` | Projekt-ID; Platzhalter, beim Deploy ersetzt |
| `GOOGLE_CLOUD_LOCATION` | `europe-west3` | Region für RAG Engine, Sessions und Memory Bank |
| `GOOGLE_CLOUD_STORAGE_BUCKET` | `BUCKET_NAME` | Bucket für Artefakte; Platzhalter, ersetzt durch `_BUCKET` |
| `GOOGLE_GENAI_USE_ENTERPRISE` | `TRUE` | Gemini über die Agent Platform (kein API-Key) |
| `LLM_LOCATION` | `eu` | Endpunkt der Gemini-Aufrufe (Multi-Region, weniger 429) |
| `SESSION_BACKEND` | `VERTEX` | Persistente Sessions in Agent Runtime |
| `MEMORY_BANK_LOCATION` | `europe-west3` | Region der Agent Runtime |
| `AGENT_ENGINE_ID` | *(leer)* | Leer: Runtime `agentic-ai-engineering-memory` wiederverwenden oder anlegen |
| `RAG_CORPUS` | *(leer)* | Leer: Korpus mit dem Anzeigenamen der App wiederverwenden oder anlegen |
| `DEFAULT_AGENT_ID` | `greeting_agent` | Agent beim Verbindungsaufbau |
| `DEFAULT_LLM_MODEL` | `gemini-3.5-flash` | Gemini-Modell der Agenten |
| `CONCEPT_MAX_ROUNDS` | `3` | Maximale Challenge-Runden des Concept Teams |
| `CONCEPT_CHALLENGER_MODEL` | *(leer)* | Modell des Challengers; leer = `DEFAULT_LLM_MODEL` |
| `EVENTS_MCP_URL` | `http://localhost:8001/mcp` | MCP-Sidecar des Event-Agenten |
| `SUMMARY_CRITIC_URL` | `http://localhost:8010` | A2A-Sidecar des Summarizers |
| `LOG_LEVEL` | `INFO` | Minimale Log-Stufe |
| `OTEL_ENABLED` | `true` | Traces nach Cloud Trace exportieren |
| `OTEL_TRACES_SAMPLER_RATIO` | `1.0` | Anteil der Anfragen mit Trace |

**Sidecars:**

| Container | Variable | Wert |
|---|---|---|
| `eventfrog-mcp` | `EVENTFROG_API_KEY` | Secret `eventfrog-api-key` (Version `latest`) |
| `eventfrog-mcp` | `EVENTFROG_LANGUAGE`, `TZ` | `de`, `Europe/Zurich` |
| `summary-critic` | `GOOGLE_GENAI_USE_VERTEXAI`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` | `TRUE`, `PROJECT_ID`, `eu` |
| `summary-critic` | `CRITIC_MODEL` | `gemini-3.5-flash` |

Der Critic braucht keinen `A2A_API_KEY`: Als Sidecar ist er von aussen nicht erreichbar.

**Nicht gesetzt**, es gelten die Standardwerte aus `app/config.py`. Zum Ändern in die `env:`-Liste des Containers `app` aufnehmen:

| Variable | Standard | Bedeutung |
|---|---|---|
| `EMBEDDING_MODEL` | `gemini-embedding-2` | Embedding-Modell der Memory Bank |
| `EMBEDDING_LOCATION` | `eu` | Endpunkt des Embedding-Modells |
| `RAG_EMBEDDING_MODEL` | `text-embedding-005` | Embedding-Modell beim Anlegen des RAG-Korpus |
| `MEMORY_AUTO_SAVE` | `TRUE` | Jede Runde des Memory-/Event-Agenten im Hintergrund speichern |
