"""Application entrypoint – launches the FastAPI server with WebSocket chat."""

import os

import uvicorn

from app.config import configure_logging
from app.api.fastapi_app import create_app
from app.local_services import start_local_services

# Configure structured logging before anything else
configure_logging()

# Module-level app instance (used by uvicorn in both local and Cloud Run)
app = create_app()


def main() -> None:
    """Start the app for local development, together with its dependencies.

    The MCP server of the events agent and the A2A summary critic start as
    child processes (app/local_services.py); START_LOCAL_SERVICES=false turns
    that off. They are started here, in the reloader's parent process, so a
    code reload restarts the app but not the services.
    """
    if os.getenv("START_LOCAL_SERVICES", "true").lower() not in ("0", "false", "no"):
        start_local_services()

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(
        "agentic_ai_main:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        reload_dirs=["app"],
    )


if __name__ == "__main__":
    main()
