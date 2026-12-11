"""Start the app's local dependencies for development (no Docker needed).

``uv run python agentic_ai_main.py`` starts, next to the app:

==================  =====  =====================================  ==================
Service             Port   Used by                                Configured by
==================  =====  =====================================  ==================
eventfrog-mcp       8001   Events agent (MCP tools)               EVENTS_MCP_URL
summary-critic      8010   Summarizer pipeline (A2A critic)       SUMMARY_CRITIC_URL
==================  =====  =====================================  ==================

Each service runs as a child process with the project's Python, so it works on
Linux, macOS and Windows. A service is skipped if its URL points to another host
(e.g. Cloud Run or Hugging Face) or if its port already answers (e.g. started with
``docker compose up -d``). Output goes to ``logs/<service>.log``. The children are
stopped when the app stops.

Cloud Run starts the app with ``uvicorn agentic_ai_main:app`` and never runs this.
"""

from __future__ import annotations

import atexit
import os
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import structlog

from app import config

logger = structlog.get_logger(__name__)

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "logs"
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


@dataclass
class LocalService:
    name: str
    url: str                    # where the app expects the service
    command: list[str]          # started from the repo root
    env: dict[str, str] = field(default_factory=dict)
    required_env: tuple[str, ...] = ()  # skipped (with a warning) if one is missing

    @property
    def host_port(self) -> tuple[str, int]:
        u = urlparse(self.url)
        return u.hostname or "localhost", u.port or (443 if u.scheme == "https" else 80)

    @property
    def is_local(self) -> bool:
        return self.host_port[0] in _LOCAL_HOSTS


def services() -> list[LocalService]:
    """The app's dependencies with the settings docker-compose.yml gives them."""
    py = sys.executable
    events_port = str(urlparse(config.EVENTS_MCP_URL).port or 8001)
    critic_port = str(urlparse(config.SUMMARY_CRITIC_URL).port or 8010)
    return [
        LocalService(
            name="eventfrog-mcp",
            url=config.EVENTS_MCP_URL,
            command=[py, "mcp_servers/eventfrog/eventfrog_mcp.py"],
            env={"MCP_TRANSPORT": "streamable-http", "HOST": "127.0.0.1", "PORT": events_port,
                 # "Next weekend" is computed in Swiss time.
                 "TZ": "Europe/Zurich"},
            required_env=("EVENTFROG_API_KEY",),
        ),
        LocalService(
            name="summary-critic",
            url=config.SUMMARY_CRITIC_URL,
            command=[py, "-m", "uvicorn", "critic_agent:app", "--app-dir", "external_agents/summary_critic",
                     "--host", "127.0.0.1", "--port", critic_port],
            env={"PORT": critic_port,
                 "GOOGLE_GENAI_USE_VERTEXAI": os.getenv("CRITIC_USE_VERTEXAI", "TRUE"),
                 # Same Gemini location as the app's agents (fewer 429 than one region).
                 "GOOGLE_CLOUD_LOCATION": config.LLM_LOCATION,
                 "A2A_API_KEY": config.SUMMARY_CRITIC_API_KEY},
        ),
    ]


def _port_open(host: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection(("127.0.0.1" if host in _LOCAL_HOSTS else host, port), timeout):
            return True
    except OSError:
        return False


def _stop(processes: list[tuple[LocalService, subprocess.Popen]]) -> None:
    for svc, proc in processes:
        if proc.poll() is None:
            proc.terminate()
    for svc, proc in processes:
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        logger.info("Local service stopped", service=svc.name)


def start_local_services(timeout: float = 30.0) -> list[subprocess.Popen]:
    """Start the dependencies that are local and not running yet; wait until they listen."""
    started: list[tuple[LocalService, subprocess.Popen]] = []
    for svc in services():
        host, port = svc.host_port
        if not svc.is_local:
            logger.info("Local service skipped: remote URL", service=svc.name, url=svc.url)
            continue
        if _port_open(host, port):
            logger.info("Local service already running", service=svc.name, port=port)
            continue
        missing = [k for k in svc.required_env if not os.getenv(k)]
        if missing:
            logger.warning("Local service not started: variable missing in .env", service=svc.name, missing=missing)
            continue
        LOG_DIR.mkdir(exist_ok=True)
        log_path = LOG_DIR / f"{svc.name}.log"
        with open(log_path, "ab") as log:
            proc = subprocess.Popen(svc.command, cwd=ROOT, env={**os.environ, **svc.env},
                                    stdout=log, stderr=subprocess.STDOUT)
        started.append((svc, proc))

    atexit.register(_stop, started)

    deadline = time.monotonic() + timeout
    for svc, proc in started:
        host, port = svc.host_port
        while not _port_open(host, port) and proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.3)
        log = (LOG_DIR / f"{svc.name}.log").relative_to(ROOT)
        if _port_open(host, port):
            logger.info("Local service started", service=svc.name, url=svc.url, pid=proc.pid, log=str(log))
        else:
            logger.error("Local service failed to start", service=svc.name, exit_code=proc.poll(), log=str(log))
    return [proc for _, proc in started]
