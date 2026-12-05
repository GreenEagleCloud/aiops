"""Summarizer agent – summarizes pasted texts and uploaded documents."""

from google.adk.agents import LlmAgent
from google.adk.tools import load_artifacts

from app import config
from app.agent_repo.summarizer_agent.prompt import SUMMARIZER_AGENT_INSTRUCTION


summarizer_agent = LlmAgent(
    name="summarizer_agent",
    model=config.DEFAULT_LLM_MODEL,
    description="Agent that summarizes texts and uploaded documents (PDF, TXT, MD, DOCX, ...).",
    instruction=SUMMARIZER_AGENT_INSTRUCTION,
    tools=[
        # Uploaded binary files (e.g. PDFs) are stored as session artifacts by the
        # SaveFilesAsArtifactsPlugin. load_artifacts lets the agent re-open files
        # uploaded in earlier turns (e.g. "summarize the first document again").
        load_artifacts,
    ],
)
