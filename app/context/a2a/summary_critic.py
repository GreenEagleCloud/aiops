"""Client side of the external summary critic (A2A agent, see external_agents/summary_critic).

``RemoteA2aAgent`` is a proxy agent: it fetches the remote agent card
(``/.well-known/agent-card.json``), converts the new session events (user request,
tool results, the summary) into an A2A message, sends it via JSON-RPC
``message/send`` and turns the A2A reply back into ADK events. For the parent
agent it looks like any local sub-agent.
"""

import httpx
from a2a.client import ClientConfig, ClientFactory
from google.adk.agents.remote_a2a_agent import AGENT_CARD_WELL_KNOWN_PATH, RemoteA2aAgent

from app import config


def create_summary_critic() -> RemoteA2aAgent | None:
    """Return a proxy to the remote critic, or None if SUMMARY_CRITIC_URL is empty."""
    url = config.SUMMARY_CRITIC_URL.rstrip("/")
    if not url:
        return None
    headers = ({"Authorization": f"Bearer {config.SUMMARY_CRITIC_API_KEY}"}
               if config.SUMMARY_CRITIC_API_KEY else {})
    # Hugging Face free Spaces sleep when idle; the first call may take a while.
    http = httpx.AsyncClient(headers=headers, timeout=httpx.Timeout(120.0, connect=10.0))
    return RemoteA2aAgent(
        name="summary_critic",
        description="External agent (A2A) that evaluates the summary just written.",
        agent_card=f"{url}{AGENT_CARD_WELL_KNOWN_PATH}",
        a2a_client_factory=ClientFactory(config=ClientConfig(httpx_client=http, streaming=False)),
    )
