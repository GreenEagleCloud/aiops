"""Summarizer-Agent für die ADK-Evaluation (adk web, adk eval, pytest).

Dieser Ordner ist ein ADK-Agent-Ordner: ``adk web evals`` listet ihn als App
"summarizer_agent" und zeigt die Eval Sets (``*.evalset.json``) daneben im Tab
«Eval». ``root_agent`` ist der echte Summarizer aus app/agent_repo, mit zwei
Unterschieden, damit die Evaluation reproduzierbar und unabhängig bleibt:

- ohne den externen A2A-Critic (er bewertet selbst und gehört nicht zum
  Verhalten des Summarizers),
- ohne das Eventfrog-MCP-Toolset (braucht einen laufenden MCP-Server und
  Live-Daten; die Eval-Fälle prüfen Zusammenfassen und Session-State).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# adk web / adk eval importieren diesen Ordner ohne das Projektverzeichnis im
# Suchpfad; das Paket app liegt zwei Ebenen höher.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from google.adk.tools.mcp_tool import McpToolset  # noqa: E402

from app import config  # noqa: E402  (lädt .env)
from app.agent_repo.summarizer_agent.agent import summarizer_agent  # noqa: E402

# Das LLM-as-a-Judge der ADK (final_response_match_v2, Rubriken) baut seinen
# Gemini-Client aus den Umgebungsvariablen. Erst NACH dem Import von app.config
# setzen: RAG Engine und Memory Bank behalten ihre Region (config-Konstanten),
# nur der Judge läuft wie die Agenten über den Endpunkt "eu" (weniger 429).
os.environ["GOOGLE_CLOUD_LOCATION"] = config.LLM_LOCATION

root_agent = summarizer_agent.clone(
    update={"tools": [t for t in summarizer_agent.tools if not isinstance(t, McpToolset)]}
)
