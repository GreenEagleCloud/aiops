"""RAG tool: semantic search in the Agent Platform RAG Engine corpus.

``search_knowledge_base`` is a plain function tool. It calls the RAG Engine
``retrieveContexts`` API through ``rag_engine_handler`` and returns the best
matching chunks with their source, so the agent can answer grounded in the
corpus and cite the documents.

Why not ADK's ``VertexAiRagRetrieval``? For Gemini models it registers Gemini's
*built-in* retrieval tool, which (like ``google_search``) cannot be combined
with function tools in one request, and it needs the corpus name when the agent
is built. This tool resolves the corpus lazily on the first call and works next
to the other tools of the summarizer.

Sample corpus: data/rag_corpus/ (upload with ``scripts/seed_rag_corpus.py``).
"""

from __future__ import annotations

import structlog

from app.context.rag.rag_engine_handler import rag_engine_handler

logger = structlog.get_logger(__name__)

_MAX_RESULTS = 10


async def search_knowledge_base(query: str, max_results: int = 5) -> dict:
    """Search the knowledge base by meaning: the course notes (agentic AI, Google
    ADK, tools, MCP, A2A, agent teams, memory, artifacts and RAG) and the documents
    the user uploaded (PDF, Word, PowerPoint, Markdown, text).

    Use it for questions about the course content or the uploaded documents.
    Phrase the query as a specific question or keywords.

    Args:
        query: What to look for, e.g. "difference between graph-based and dynamic workflows".
        max_results: Number of passages to return (1-10, default 5).

    Returns:
        status and a list of results, each with source document, relevance score and text.
    """
    query = query.strip()
    if not query:
        return {"status": "error", "error": "empty query"}
    max_results = max(1, min(int(max_results), _MAX_RESULTS))
    try:
        results = await rag_engine_handler.retrieve(query, top_k=max_results)
    except Exception as e:  # noqa: BLE001 - report to the model instead of failing the turn
        logger.warning("Knowledge base search failed", query=query, exc_info=True)
        return {"status": "error", "error": f"knowledge base not available: {e}"}
    if not results:
        return {"status": "no_results", "results": []}
    return {"status": "success", "results": results}


__all__ = ["search_knowledge_base"]
