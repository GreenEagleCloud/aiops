"""Handler for agent team management and orchestration."""

import io
import mimetypes
import zipfile
from collections.abc import AsyncGenerator
from pathlib import PurePath
from xml.etree import ElementTree

import structlog

from google.adk.runners import Runner
from google.genai.types import Blob, Content, Part

from app import config
from app.agent_repo import get_agent
from app.handlers.activity import activity_updates
from app.handlers.agent_team_app import create_agent_app
from app.handlers.session_handler import SessionHandler
from app.context.artifacts.artifact_service_handler import artifact_service_handler
from app.context.memory.memory_bank_handler import memory_bank_handler
from app.context.state import describe_session

logger = structlog.get_logger(__name__)

_TEXT_MIME_PREFIXES = ("text/", "application/json", "application/xml",
                       "application/javascript", "application/x-yaml")
_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
# Extensions browsers often send without (or with a generic) MIME type.
_EXTENSION_MIME = {".md": "text/markdown", ".markdown": "text/markdown",
                   ".yaml": "application/x-yaml", ".yml": "application/x-yaml",
                   ".docx": _DOCX_MIME}


def _resolve_mime(name: str, mime: str | None) -> str:
    """Return a usable MIME type, guessing from the file extension if needed."""
    if mime and mime != "application/octet-stream":
        return mime
    ext = PurePath(name).suffix.lower()
    return _EXTENSION_MIME.get(ext) or mimetypes.guess_type(name)[0] or "application/octet-stream"


def _extract_docx_text(data: bytes) -> str:
    """Extract the plain text of a .docx file (stdlib only, one line per paragraph)."""
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        root = ElementTree.fromstring(zf.read("word/document.xml"))
    return "\n".join(
        "".join(t.text or "" for t in para.iter(f"{ns}t"))
        for para in root.iter(f"{ns}p")
    )


class AgentTeamHandler:

    def __init__(self, session_handler: SessionHandler) -> None:
        self._session_handler = session_handler
        self.session_id: str | None = None
        self.runner: Runner | None = None
        self.agent_id: str | None = None

    async def create_agent_team_runner(self, agent_id: str) -> str:
        """Set up a runner for *agent_id*, reusing any existing session."""
        try:
            agent = get_agent(agent_id)
            agent_app = create_agent_app(agent, app_name=f"{agent_id}_app")

            session = await self._session_handler.get_or_create_session(
                app_name=agent_app.name,
                agent_id=agent_id,
            )

            self.session_id = session.id
            self.agent_id = agent_id

            runner_kwargs = dict(
                app=agent_app,
                session_service=self._session_handler.service,
                artifact_service=artifact_service_handler.service,
            )
            if memory_bank_handler.service is not None:
                runner_kwargs["memory_service"] = memory_bank_handler.service

            self.runner = Runner(**runner_kwargs)

            logger.info(
                "Created agent runner",
                agent_id=agent_id,
                session_id=self.session_id,
            )

        except KeyError:
            logger.error("Unknown agent requested", agent_id=agent_id)
            raise ValueError(f"Unknown agent: {agent_id}")
        except Exception as e:
            logger.error(
                "Failed to create agent runner",
                agent_id=agent_id,
                error=str(e),
            )
            raise

        return self.session_id

    async def switch_agent(self, agent_id: str) -> str:
        """Switch to a different agent, resuming its existing session."""
        logger.info("Switching agent", from_agent=self.agent_id, to_agent=agent_id)
        return await self.create_agent_team_runner(agent_id)

    async def create_new_session(self) -> str:
        """Reset the session for the current agent and return the new session_id."""
        if not self.agent_id:
            raise ValueError("No agent is currently active.")
        agent = get_agent(self.agent_id)
        agent_app = create_agent_app(agent, app_name=f"{self.agent_id}_app")
        session = await self._session_handler.reset_session(
            app_name=agent_app.name,
            agent_id=self.agent_id,
        )
        self.session_id = session.id
        runner_kwargs = dict(
            app=agent_app,
            session_service=self._session_handler.service,
            artifact_service=artifact_service_handler.service,
        )
        if memory_bank_handler.service is not None:
            runner_kwargs["memory_service"] = memory_bank_handler.service
        self.runner = Runner(**runner_kwargs)
        logger.info("Created new session", agent_id=self.agent_id, session_id=self.session_id)
        return self.session_id

    @staticmethod
    def _build_user_content(
        text: str,
        files: list[dict] | None = None,
    ) -> Content:
        """Build a ``Content`` message from text and optional file attachments.

        Each file dict is expected to have:
          - ``name`` (str): filename
          - ``mime`` (str): MIME type
          - ``data`` (bytes): raw file bytes

        Text-decodable files (text/*, application/json, …) are inlined as
        text parts so the model can reason over them directly. Binary files
        are sent as ``inline_data`` parts.
        """
        parts: list[Part] = []

        if files:
            for f in files:
                data: bytes = f["data"]
                name: str = f.get("name", "file")
                mime = _resolve_mime(name, f.get("mime"))

                if mime == _DOCX_MIME:
                    # Gemini cannot read Word files natively → extract the text.
                    try:
                        parts.append(Part(text=f"[File: {name}]\n{_extract_docx_text(data)}"))
                    except Exception:
                        logger.warning("Failed to extract text from DOCX", name=name, exc_info=True)
                        parts.append(Part(text=f"[File: {name}] (could not be read)"))
                elif any(mime.startswith(p) for p in _TEXT_MIME_PREFIXES):
                    # Decode to string so the LLM can read it directly
                    try:
                        decoded = data.decode("utf-8")
                    except UnicodeDecodeError:
                        decoded = data.decode("latin-1")
                    parts.append(Part(text=f"[File: {name}]\n{decoded}"))
                else:
                    # Binary files (PDF, images, ...) are passed to the model as-is.
                    # display_name becomes the artifact filename in
                    # SaveFilesAsArtifactsPlugin (shown in the Artifacts panel).
                    parts.append(Part(inline_data=Blob(mime_type=mime, data=data, display_name=name)))

        if text:
            parts.append(Part(text=text))

        if not parts:
            parts.append(Part(text=""))

        return Content(parts=parts, role="user")

    async def _log_session(self) -> None:
        """Fetch the current session and log it in a structured way.

        Logs the state (grouped by scope) and the events of the last turn
        (author, kind, tool names, state/artifact deltas), see
        app/context/state/session_inspector.py.
        """
        try:
            session = await self._session_handler.service.get_session(
                app_name=f"{self.agent_id}_app",
                user_id=config.USER_ID,
                session_id=self.session_id,
            )
            if session is None:
                return
            described = describe_session(session)
            last_invocation = session.events[-1].invocation_id if session.events else None
            logger.info(
                "Session after turn",
                session_id=described["id"],
                app_name=described["app_name"],
                user_id=described["user_id"],
                event_count=described["event_count"],
                invocation_count=described["invocation_count"],
                last_update_time=described["last_update_time"],
                state=described["state"],
                turn_events=[
                    {k: v for k, v in e.items() if k not in ("id", "invocation_id")}
                    for e in described["events"]
                    if e["invocation_id"] == last_invocation
                ],
            )
        except Exception:
            logger.warning("Failed to log session state", exc_info=True)

    def _is_internal_handoff(self, event) -> bool:
        """True for the structured output of a sub-agent inside a workflow.

        In a workflow (e.g. the concept team) such JSON is a hand-off to the
        orchestrating code, not a chat message: the workflow renders it itself.
        Structured output of the root agent is still shown.
        """
        if not isinstance(event.output, (dict, list)):
            return False
        return event.author != self._root_name()

    def _root_name(self) -> str | None:
        """Name of the current root agent (author of its events)."""
        return get_agent(self.agent_id).name if self.agent_id else None

    async def get_agent_response(self, user_query: str, *, files: list[dict] | None = None) -> str:
        """Send a user query and return the final agent response text."""
        if not self.runner or not self.session_id:
            raise RuntimeError("Agent team runner has not been created yet.")

        user_message = self._build_user_content(user_query, files)

        try:
            final_response_text = ""
            for event in self.runner.run(
                user_id=config.USER_ID,
                session_id=self.session_id,
                new_message=user_message,
            ):
                if self._is_internal_handoff(event):
                    continue
                # Pipelines (e.g. summarizer + critic) produce one final response
                # per agent: keep all of them, in order.
                if event.is_final_response() and event.content and event.content.parts:
                    text = "".join(part.text for part in event.content.parts if part.text)
                    if text:
                        final_response_text += ("\n\n---\n\n" if final_response_text else "") + text

            logger.info(
                "Received response from agent team",
                response_length=len(final_response_text),
            )
            await self._log_session()
            return final_response_text

        except Exception as e:
            logger.error(
                "Failed to get response from agent team",
                error=str(e),
            )
            raise

    async def stream_agent_response(
        self,
        user_query: str,
        *,
        files: list[dict] | None = None,
    ) -> AsyncGenerator[dict, None]:
        """Stream events from the agent runner via run_async.

        Yields dicts with keys: ``type`` (event kind) and ``content`` (text).
        Only events that carry textual content are yielded as messages. In
        addition, ``type: "activity"`` dicts report which agent is working on
        what (``agent``, ``state``, ``detail``, optional ``label``) for the
        work-in-progress panel of the UI.

        Args:
            user_query: The user's text message.
            files: Optional list of dicts with keys ``name``, ``mime``, ``data`` (bytes).
        """
        if not self.runner or not self.session_id:
            raise RuntimeError("Agent team runner has not been created yet.")

        user_message = self._build_user_content(user_query, files)
        root = self._root_name()

        try:
            async for event in self.runner.run_async(
                user_id=config.USER_ID,
                session_id=self.session_id,
                new_message=user_message,
            ):
                # Activity also for hidden hand-offs: the challenger's verdict
                # is not shown as a message, but it marks the challenger as done.
                for item in activity_updates(event, root):
                    yield {"type": "activity", **item}
                if self._is_internal_handoff(event):
                    continue
                # Extract text from event content parts
                if event.content and event.content.parts:
                    text = "".join(
                        part.text for part in event.content.parts if part.text
                    )
                    if text:
                        yield {
                            "type": "final" if event.is_final_response() else "partial",
                            "author": event.author or "agent",
                            "content": text,
                        }

        except Exception as e:
            logger.error("Streaming error", error=str(e))
            yield {"type": "error", "author": "system", "content": str(e)}
            return

        await self._log_session()
    