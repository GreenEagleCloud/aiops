"""App factory for agent management and orchestration."""

from google.adk.agents import BaseAgent
from google.adk.apps.app import App
from google.adk.plugins.save_files_as_artifacts_plugin import SaveFilesAsArtifactsPlugin


def create_agent_app(agent: BaseAgent, app_name: str | None = None) -> App:
    """Create an ADK App wrapping the given agent.

    ``app_name`` defaults to ``<agent.name>_app``. Pass ``<agent_id>_app`` when the
    registered root agent is a composite (e.g. summarizer + critic pipeline), so
    sessions and artifacts stay under the agent id the UI uses.
    """
    return App(
        name=app_name or f"{agent.name}_app",
        root_agent=agent,
        plugins=[SaveFilesAsArtifactsPlugin()],
    )
