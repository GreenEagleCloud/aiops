"""Knowledge agent – answers course questions from the RAG Engine corpus.

Corpus: Agent Platform RAG Engine (app/context/rag/rag_engine_handler.py), sample
documents in data/rag_corpus/ (upload with scripts/seed_rag_corpus.py). The RAG
Docs panel in the UI lists, imports (gs://...) and deletes corpus documents.
"""

from google.adk.agents import LlmAgent

from app.agent_repo.models import gemini
from app.agent_repo.knowledge_agent.prompt import KNOWLEDGE_AGENT_INSTRUCTION
from app.context.rag.rag_tools import search_knowledge_base


knowledge_agent = LlmAgent(
    name="knowledge_agent",
    model=gemini(),
    description="Answers questions about the course content from the RAG knowledge base, with sources.",
    instruction=KNOWLEDGE_AGENT_INSTRUCTION,
    tools=[search_knowledge_base],
)
