# =============================================================================
# Image der Haupt-App (FastAPI + ADK-Agenten + Chat-UI) für Cloud Run.
#
# Build aus dem Projektverzeichnis (Kontext ".", Dockerfile in deploy/):
#   docker build -f deploy/Dockerfile -t agentic-ai-engineering .
# Lokal starten (Google-Zugang über die Application Default Credentials):
#   docker run --rm -p 8080:8080 --env-file .env \
#     -v ~/.config/gcloud:/home/app/.config/gcloud:ro agentic-ai-engineering
#
# Cloud Build baut das Image mit deploy/cloudbuild.yaml. Der Event-MCP-Server und
# der Summary-Critic laufen auf Cloud Run als Sidecars mit eigenen Images
# (siehe deploy/service.yaml), nicht in diesem Container.
# =============================================================================

# ── Stufe 1: Abhängigkeiten ──────────────────────────────────────────────────
# Version wie .python-version und requires-python in pyproject.toml.
FROM python:3.15.2-slim AS deps

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_COMPILE_BYTECODE=1

WORKDIR /build
COPY pyproject.toml uv.lock ./

# Installiert genau die Versionen aus uv.lock (die lokal getestete Umgebung):
# - --frozen bricht ab, wenn uv.lock nicht zu pyproject.toml passt.
# - --no-dev lässt die dev-Gruppe weg (ADK-Evaluation läuft nur lokal).
# - --no-install-project: Die App wird nicht als Paket installiert, sondern als
#   Quellcode kopiert (Stufe 2).
# uv wird nur hier gebraucht und landet nicht im Laufzeit-Image.
RUN pip install --no-cache-dir uv \
 && uv sync --frozen --no-dev --no-install-project


# ── Stufe 2: Laufzeit ────────────────────────────────────────────────────────
FROM python:3.15.2-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    PORT=8080

# Ohne root-Rechte laufen: Die App schreibt nichts ins Dateisystem
# (Sessions, Memory und Artefakte liegen in Google Cloud).
RUN useradd --create-home --uid 10001 app

COPY --from=deps /opt/venv /opt/venv

WORKDIR /app
# Nur was zur Laufzeit gebraucht wird: Einstiegspunkt und Paket app/ (enthält
# Agenten, Chat-UI, Design-Tokens, IBM-Plex-Schriften und das Logo).
COPY agentic_ai_main.py ./
COPY app/ ./app/

USER app
EXPOSE 8080

# Cloud Run setzt PORT (Standard 8080). uvicorn ohne --reload; die Proxy-Header
# von Cloud Run (X-Forwarded-Proto: https) werden übernommen, damit die App
# https/wss-URLs erkennt. exec ersetzt die Shell, damit SIGTERM beim
# Herunterskalieren direkt bei uvicorn ankommt (sauberes Beenden).
CMD ["sh", "-c", "exec uvicorn agentic_ai_main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*' --timeout-graceful-shutdown 8"]
