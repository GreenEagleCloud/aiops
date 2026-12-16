# Python 3.15.2 + uv environment for `agentic-ai-engine-hs-2026`

Run on: 2026-12-03 (CET) on Linux (7.2.15-4-omarchy)

Goal: Python 3.15.2 (https://www.python.org/downloads/release/python-3152/,
released Oct 25, 2026, maintenance/security release) and a uv environment for the
repo, whose `pyproject.toml` requires `requires-python = "==3.15.2"` and whose
`.python-version` is `3.15.2`.

## 0. Check the starting point

```bash
cd /home/gerald/git/AIOPS/agentic-ai-engine-hs-2026
ls -la
cat pyproject.toml
cat .python-version          # -> 3.15.2
uv --version                 # -> uv 0.13.9 (mise shim: ~/.local/share/mise/shims/uv)
python3 --version            # -> Python 3.14.9 (system Python, NOT sufficient)
uv python list --all-versions | grep -i "3\.15"
# cpython-3.15.2-linux-x86_64-gnu              <download available>
# cpython-3.15.2+freethreaded-linux-x86_64-gnu <download available>
```

## 1. Install Python 3.15.2

`uv` installs a managed CPython build (python-build-standalone, SHA-256
verified); no build from the python.org source tarball is needed.

```bash
uv python install 3.15.2
# Downloading cpython-3.15.2-linux-x86_64-gnu (download) (36.6MiB)
#  Downloaded cpython-3.15.2-linux-x86_64-gnu (download)
# Installed Python 3.15.2 in 518ms
#  + cpython-3.15.2-linux-x86_64-gnu (python3.15)
```

Verify the installation:

```bash
uv python find 3.15.2
# /home/gerald/.local/share/uv/python/cpython-3.15.2-linux-x86_64-gnu/bin/python3.15

uv python list 3.15.2
# cpython-3.15.2-linux-x86_64-gnu  /home/gerald/.local/share/../bin/python3.15 -> .../cpython-3.15.2-linux-x86_64-gnu/bin/python3.15
# cpython-3.15.2-linux-x86_64-gnu  /home/gerald/.local/share/uv/python/cpython-3.15.2-linux-x86_64-gnu/bin/python3.15
```

## 2. Create the virtual environment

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

## 3. Install dependencies (including the dev group)

```bash
uv sync
# -> 125 packages installed in .venv, uv.lock regenerated (301958 bytes)
```

By default `uv sync` also installs the `[dependency-groups] dev`
(pytest, pytest-asyncio, pytest-cov, google-adk[eval,otel]).
For the Cloud Run build, as in `deploy/Dockerfile`, use `uv sync --no-dev`.

Excerpt of the installed versions:

```bash
uv pip list | wc -l                                  # 126 (including header)
uv pip list | grep -Ei "google-adk|fastapi|a2a-sdk"
# a2a-sdk                                    0.3.26
# fastapi                                    0.165.1
# google-adk                                 2.15.1
# opentelemetry-instrumentation-fastapi      0.66b2
```

## 4. Verification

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
# PytestConfigWarning: No files were found in testpaths (tests/ did not exist yet)
# Coverage HTML written to dir htmlcov
# 1 warning in 0.11s   -> exit code 0
```

Note: at that time `pytest` ran but found no tests yet (`testpaths = ["tests"]`,
the `tests/` folder was missing in the repo). It creates `htmlcov/` (gitignored).

## 5. Activate / daily use

```bash
cd /home/gerald/git/AIOPS/agentic-ai-engine-hs-2026
source .venv/bin/activate        # or: uv run <cmd> (activates nothing, uses .venv automatically)
python --version                 # Python 3.15.2
uv run python agentic_ai_main.py # starts the FastAPI/uvicorn server (PORT, default 8000)
```

## Known open points at the time (not install blockers)

1. **Application Default Credentials missing.** `uv run python -c "from app.api.fastapi_app import create_app; create_app()"`
   fails with `google.auth.exceptions.DefaultCredentialsError`, because `google-cloud-storage`
   expects a Google project/ADC on import. Before starting, copy `.env.example` to `.env`, fill it in
   and/or run `gcloud auth application-default login`.
   The import chain `app.config` -> `app.api.fastapi_app` itself works under 3.15.2.
2. **The project is not installed as a package.** `pyproject.toml` has no `[build-system]` block,
   so `uv sync` treats the project as a *virtual project* (`source = { virtual = "." }` in `uv.lock`):
   the dependencies go into `.venv`, but `app/` and `scripts/` do not go into `site-packages`.
   This is correct for `uv run` / `python agentic_ai_main.py`; if `pip install .`
   (Cloud Run image) should install the project itself, a `[build-system]` block is missing.
3. `uv.lock` was new and not yet versioned (`git status: ?? uv.lock`). According to the comment in
   `.gitignore`, the lock file should be committed (`#   it is generally recommended to include uv.lock in version control.`).

## Alternative: build from the python.org source tarball (NOT run)

If CPython must come from the official source build (instead of uv-managed):

```bash
# https://www.python.org/ftp/python/3.15.2/Python-3.15.2.tar.xz  (26.7 MB, SHA-256 see release page)
tar -xf Python-3.15.2.tar.xz && cd Python-3.15.2
./configure --enable-optimizations --prefix="$HOME/.local/python3.15.2"
make -j"$(nproc)" && make altinstall
~/.local/python3.15.2/bin/python3.15 --version
uv venv --python "$HOME/.local/python3.15.2/bin/python3.15" .venv && uv sync
```
