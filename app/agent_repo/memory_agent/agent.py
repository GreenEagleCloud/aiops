"""Memory agent – a personal assistant that remembers the user across sessions.

Long-term memory is Vertex AI Memory Bank (``VertexAiMemoryBankService``, see
app/context/memory/memory_bank_handler.py), passed to the Runner as memory_service.
Memories are scoped per app (``memory_agent_app``) and user (``config.USER_ID``).
"""

from google.adk.agents import LlmAgent
from google.adk.tools import load_memory

from app import config
from app.agent_repo.models import gemini
from app.agent_repo.memory_agent.prompt import MEMORY_AGENT_INSTRUCTION
from app.context.memory.memory_tools import (MemoryPreloadTool, auto_save_to_memory, memorize_session,
                                            remember_fact)


memory_agent = LlmAgent(
    name="memory_agent",
    model=gemini(),
    description="Personal assistant that remembers you across sessions (Vertex AI Memory Bank).",
    instruction=MEMORY_AGENT_INSTRUCTION,
    tools=[
        MemoryPreloadTool(),  # built-in preload_memory, adapted: relevant memories → system instruction
        load_memory,          # built-in: the model searches the memory on demand
        memorize_session,     # own: whole session → Memory Bank (fact extraction)
        remember_fact,        # own: one explicit fact → Memory Bank
    ],
    after_agent_callback=auto_save_to_memory,
)
