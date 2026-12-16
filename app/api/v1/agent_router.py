"""Agent listing API – v1."""

import base64
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from app.agent_repo import list_agents
from app import config
from app.context.artifacts.artifact_service_handler import artifact_service_handler
from app.context.memory.memory_bank_handler import memory_bank_handler
from app.context.rag.rag_engine_handler import MAX_UPLOAD_BYTES, SUPPORTED_EXTENSIONS, rag_engine_handler
from app.context.state import describe_session
from app.handlers.session_handler import session_handler

agent_router = APIRouter(prefix="/api/v1", tags=["agents"])


@agent_router.get("/agents")
async def get_agents() -> dict:
    """Return all registered agents and the current default."""
    return {"agents": list_agents(), "default": config.DEFAULT_AGENT_ID}


@agent_router.get("/artifacts")
async def get_artifacts(agent_id: str = Query(..., description="Agent ID")) -> dict:
    """Return all artifact filenames for the given agent's current session."""
    app_name = f"{agent_id}_app"
    session_id = session_handler._agent_session_mapping.get(agent_id)
    if not session_id:
        return {"artifacts": []}
    keys = await artifact_service_handler.service.list_artifact_keys(
        app_name=app_name,
        user_id=config.USER_ID,
        session_id=session_id,
    )
    return {"artifacts": keys}


@agent_router.get("/artifacts/download")
async def download_artifact(
    agent_id: str = Query(..., description="Agent ID"),
    filename: str = Query(..., description="Artifact filename"),
) -> Response:
    """Download a single artifact by filename."""
    app_name = f"{agent_id}_app"
    session_id = session_handler._agent_session_mapping.get(agent_id)
    if not session_id:
        return Response(content="No session found", status_code=404)

    part = await artifact_service_handler.service.load_artifact(
        app_name=app_name,
        user_id=config.USER_ID,
        session_id=session_id,
        filename=filename,
    )
    if part is None:
        return Response(content="Artifact not found", status_code=404)

    if part.text:
        data = part.text.encode("utf-8")
        mime = "text/plain"
    elif part.inline_data:
        data = part.inline_data.data
        mime = part.inline_data.mime_type or "application/octet-stream"
    else:
        return Response(content="Artifact has no content", status_code=404)

    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    if mime == "text/html":
        # Concept documents open in a browser tab. The sandbox gives the page an
        # opaque origin: its scripts (theme toggle, navigation) run, but cannot
        # reach the app's cookies, storage or API.
        headers = {"Content-Disposition": f'inline; filename="{filename}"',
                   "Content-Security-Policy": "sandbox allow-scripts"}
    return Response(content=data, media_type=mime, headers=headers)


@agent_router.get("/session")
async def get_session(
    agent_id: str = Query(..., description="Agent ID"),
    max_events: int = Query(50, ge=1, le=500, description="Return only the last N events"),
) -> dict:
    """Return the agent's current session: metadata, state by scope and events."""
    session_id = session_handler._agent_session_mapping.get(agent_id)
    if not session_id:
        return {"session": None}
    session = await session_handler.service.get_session(
        app_name=f"{agent_id}_app",
        user_id=config.USER_ID,
        session_id=session_id,
    )
    if session is None:
        return {"session": None}
    return {"session": describe_session(session, max_events=max_events)}


@agent_router.get("/memories")
async def get_memories(
    agent_id: str = Query(..., description="Agent ID"),
    query: str = Query("*", description="Search query for memory facts"),
) -> dict:
    """Return memory facts for the given agent's user scope."""
    app_name = f"{agent_id}_app"
    if memory_bank_handler.service is None:
        return {"memories": [], "error": "Memory bank not available"}
    try:
        result = await memory_bank_handler.service.search_memory(
            app_name=app_name,
            user_id=config.USER_ID,
            query=query,
        )
        facts = [
            {
                "text": entry.content.parts[0].text if entry.content and entry.content.parts else "",
                "timestamp": entry.timestamp or "",
            }
            for entry in (result.memories or [])
        ]
        return {"memories": facts}
    except Exception as e:
        return {"memories": [], "error": str(e)}


# ── RAG corpus management ───────────────────────────────────────────────


@agent_router.get("/rag/files")
async def get_rag_files() -> dict:
    """List all files in the RAG corpus."""
    if not rag_engine_handler.available:
        return {"files": [], "error": "RAG engine not available"}
    return {"files": await rag_engine_handler.list_files()}


class RagImportRequest(BaseModel):
    gcs_uris: list[str]


@agent_router.post("/rag/import")
async def import_rag_files(body: RagImportRequest) -> dict:
    """Import files from GCS URIs into the RAG corpus."""
    if not rag_engine_handler.available:
        return {"status": "error", "message": "RAG engine not available"}
    return await rag_engine_handler.import_files(body.gcs_uris)


@agent_router.post("/rag/upload")
async def upload_rag_file(file: UploadFile = File(...)) -> dict:
    """Lädt ein lokales Dokument (PDF, Markdown, Text, HTML, Word, PowerPoint, JSON)
    direkt in den RAG-Korpus, ohne Umweg über Cloud Storage.

    Eine Datei pro Anfrage (Cloud Run nimmt höchstens 32 MB pro Anfrage an).
    Gibt es im Korpus schon eine Datei mit demselben Namen, wird sie übersprungen.
    """
    if not rag_engine_handler.available:
        return {"status": "error", "message": "RAG engine not available"}
    name = Path(file.filename or "").name
    suffix = Path(name).suffix.lower()
    if not name or suffix not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        return {"status": "error", "message": f"Dateityp nicht unterstützt: {name or '?'} (erlaubt: {allowed})"}
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        return {"status": "error", "message": f"{name} ist grösser als {MAX_UPLOAD_BYTES // 2**20} MB"}
    if not data:
        return {"status": "error", "message": f"{name} ist leer"}
    if any(f["display_name"] == name for f in await rag_engine_handler.list_files()):
        return {"status": "skipped", "message": f"{name} ist schon im Korpus", "display_name": name}
    with tempfile.TemporaryDirectory() as tmp:     # RAG Engine liest den Upload von einem Dateipfad
        path = Path(tmp) / f"upload{suffix}"
        path.write_bytes(data)
        return await rag_engine_handler.upload_file(str(path), display_name=name)


@agent_router.delete("/rag/files")
async def delete_rag_file(
    file_name: str = Query(..., description="RAG file resource name"),
) -> dict:
    """Delete a file from the RAG corpus."""
    if not rag_engine_handler.available:
        return {"status": "error", "message": "RAG engine not available"}
    return await rag_engine_handler.delete_file(file_name)
