# Python 3.15.2 + uv-Umgebung für `agentic-ai-engine-hs-2026`

Ausgeführt am: 2026-12-03 (CET) auf Linux (7.2.15-4-omarchy)

Ziel: Python 3.15.2 (https://www.python.org/downloads/release/python-3152/,
Release-Datum 25. Okt. 2026, Wartungs-/Security-Release) und eine
uv-Umgebung für das Repo, dessen `pyproject.toml` `requires-python = "==3.15.2"`
und dessen `.python-version` `3.15.2` verlangt.

## 0. Ausgangszustand prüfen

```bash
cd /home/gerald/git/AIOPS/agentic-ai-engine-hs-2026
ls -la
cat pyproject.toml
cat .python-version          # -> 3.15.2
uv --version                 # -> uv 0.13.9 (mise-shim: ~/.local/share/mise/shims/uv)
python3 --version            # -> Python 3.14.9 (System-python, reicht NICHT)
uv python list --all-versions | grep -i "3\.15"
# cpython-3.15.2-linux-x86_64-gnu              <download available>
# cpython-3.15.2+freethreaded-linux-x86_64-gnu <download available>
```

## 1. Python 3.15.2 installieren

`uv` installiert einen gemanagten CPython-Build (python-build-standalone,
SHA-256-verifiziert) – kein Build aus dem python.org-Source-Tarball nötig.

```bash
uv python install 3.15.2
# Downloading cpython-3.15.2-linux-x86_64-gnu (download) (36.6MiB)
#  Downloaded cpython-3.15.2-linux-x86_64-gnu (download)
# Installed Python 3.15.2 in 518ms
#  + cpython-3.15.2-linux-x86_64-gnu (python3.15)
```

Install verifizieren:

```bash
uv python find 3.15.2
# /home/gerald/.local/share/uv/python/cpython-3.15.2-linux-x86_64-gnu/bin/python3.15

uv python list 3.15.2
# cpython-3.15.2-linux-x86_64-gnu  /home/gerald/.local/share/../bin/python3.15 -> .../cpython-3.15.2-linux-x86_64-gnu/bin/python3.15
# cpython-3.15.2-linux-x86_64-gnu  /home/gerald/.local/share/uv/python/cpython-3.15.2-linux-x86_64-gnu/bin/python3.15
```

## 2. Virtuelle Umgebung anlegen

```bash
cd /home/gerald/git/AIOPS/agentic-ai-engine-hs-2026
uv venv --python 3.15.2 .venv
# Using CPython 3.15.2
# Creating virtual environment at: .venv
# Activate with: source .venv/bin/activate

.venv/bin/python --version
# Python 3.15.2

.venv/bin/python -c "import sys; print(sys.executable, sys.version)"
# /home/gerald/git/AIOPS/agentic-ai-engine-hs-2026/.venv/bin/python 3.15.2 (main, Nov 11 2026, 00:19:20) [Clang 23.1.3 ]
```

## 3. Abhängigkeiten installieren (inkl. dev-Gruppe)

```bash
uv sync
# -> 125 Pakete in .venv installiert, uv.lock neu erzeugt (301958 Bytes)
```

`uv sync` installiert standardmäßig auch die `[dependency-groups] dev`
(pytest, pytest-asyncio, pytest-cov, google-adk[eval,otel]).
Für den Cloud-Run-Build wie in `deploy/Dockerfile` entsprechend: `uv sync --no-dev`.

Auszug der installierten Versionen:

```bash
uv pip list | wc -l                                  # 126 (inkl. Header)
uv pip list | grep -Ei "google-adk|fastapi|a2a-sdk"
# a2a-sdk                                    0.3.26
# fastapi                                    0.165.1
# google-adk                                 2.15.1
# opentelemetry-instrumentation-fastapi      0.66b2
```

## 4. Verifikation

```bash
uv run python -c "import sys; print(sys.version, sys.prefix)"
# 3.15.2 (main, Nov 11 2026, 00:19:20) [Clang 23.1.3 ] /home/gerald/git/AIOPS/agentic-ai-engine-hs-2026/.venv

uv run python -c "
import google.adk, fastapi, pydantic, uvicorn, a2a, structlog, google.genai
print('adk', google.adk.__version__); print('fastapi', fastapi.__version__); print('pydantic', pydantic.__version__)
"
# adk 2.15.1
# fastapi 0.165.1
# pydantic 2.14.4
# ok

uv run pytest
# collected 0 items
# PytestConfigWarning: No files were found in testpaths (tests/ existiert noch nicht)
# Coverage HTML written to dir htmlcov
# 1 warning in 0.11s   -> Exit-Code 0
```

Hinweis: `pytest` läuft, findet aber noch keine Tests (`testpaths = ["tests"]`,
Ordner `tests/` fehlt im Repo). Dabei entsteht `htmlcov/` (gitignored).

## 5. Aktivieren / tägliche Nutzung

```bash
cd /home/gerald/git/AIOPS/agentic-ai-engine-hs-2026
source .venv/bin/activate        # oder: uv run <cmd> (aktiviert nichts, nutzt .venv automatisch)
python --version                 # Python 3.15.2
uv run python agentic_ai_main.py # Start des FastAPI/uvicorn-Servers (PORT, Default 8000)
```

## Bekannte offene Punkte (keine Install-Blocker)

1. **Application Default Credentials fehlen.** `uv run python -c "from app.api.fastapi_app import create_app; create_app()"`
   bricht mit `google.auth.exceptions.DefaultCredentialsError`, weil `google-cloud-storage`
   beim Import ein Google-Project/ADC erwartet. Vor dem Start `cp .env.example .env`
   befüllen und/oder `gcloud auth application-default login` ausführen.
   Die Importkette `app.config` -> `app.api.fastapi_app` ist unter 3.15.2 selbst erfolgreich.
2. **Projekt wird nicht als Paket installiert.** `pyproject.toml` hat keinen `[build-system]`-Block,
   daher führt `uv sync` das Projekt als *virtual project* (`source = { virtual = "." }` in `uv.lock`):
   Abhängigkeiten landen in `.venv`, `app/`/`scripts/` aber nicht in `site-packages`.
   Für `uv run`/`python agentic_ai_main.py` ist das korrekt; soll `pip install .`
   (Cloud-Run-Image) das Projekt selbst installieren, fehlt ein `[build-system]`-Block.
3. `uv.lock` ist neu und noch unversioniert (`git status: ?? uv.lock`) – laut `.gitignore`-Kommentar
   soll die Lockdatei eingecheckt werden (`#   it is generally recommended to include uv.lock in version control.`).

## Alternative: Build aus dem python.org-Source-Tarball (NICHT ausgeführt)

Falls CPython zwingend aus dem offiziellen Source-Build stammen soll (statt uv-managed):

```bash
# https://www.python.org/ftp/python/3.15.2/Python-3.15.2.tar.xz  (26.7 MB, SHA-256 s. Release-Seite)
tar -xf Python-3.15.2.tar.xz && cd Python-3.15.2
./configure --enable-optimizations --prefix="$HOME/.local/python3.15.2"
make -j"$(nproc)" && make altinstall
~/.local/python3.15.2/bin/python3.15 --version
uv venv --python "$HOME/.local/python3.15.2/bin/python3.15" .venv && uv sync
```
