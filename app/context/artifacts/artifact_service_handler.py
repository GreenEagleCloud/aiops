"""Artifact service handler – wraps ADK GcsArtifactService for the application.

Artifacts are stored in Google Cloud Storage (``GOOGLE_CLOUD_STORAGE_BUCKET``),
locally with your gcloud application-default credentials and on Cloud Run with
the service account. If the bucket is set to an empty string, or the GCS client
cannot be created, an ``InMemoryArtifactService`` is used instead (artifacts are
lost on restart). Agent tools: app/context/artifacts/artifact_tools.py.
"""

import structlog

from google.adk.artifacts import BaseArtifactService, GcsArtifactService, InMemoryArtifactService

from app import config

logger = structlog.get_logger(__name__)


class ArtifactServiceHandler:
    """Provides a configured GCS-backed artifact service.

    A single instance should be created at application startup and
    shared across all handlers / connections.
    """

    def __init__(self) -> None:
        self._service: BaseArtifactService
        if not config.GOOGLE_CLOUD_STORAGE_BUCKET:
            self._service = InMemoryArtifactService()
            logger.info("Artifact service initialized in memory (no GOOGLE_CLOUD_STORAGE_BUCKET)")
            return
        try:
            self._service = GcsArtifactService(
                bucket_name=config.GOOGLE_CLOUD_STORAGE_BUCKET,
            )
            logger.info(
                "Artifact service initialized",
                bucket=config.GOOGLE_CLOUD_STORAGE_BUCKET,
            )
        except Exception:
            logger.warning(
                "GCS artifact service unavailable – falling back to in-memory artifacts",
                bucket=config.GOOGLE_CLOUD_STORAGE_BUCKET,
                exc_info=True,
            )
            self._service = InMemoryArtifactService()

    @property
    def service(self) -> BaseArtifactService:
        """The underlying ADK artifact service (required by ``Runner``)."""
        return self._service


# ---------------------------------------------------------------------------
# Singleton – shared across all connections for the application lifetime.
# ---------------------------------------------------------------------------

artifact_service_handler = ArtifactServiceHandler()
