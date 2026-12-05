"""RAG Engine retrieval tool (hands-on slide 124)."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from app.context.rag import rag_engine_handler as rag_module
from app.context.rag.rag_tools import search_knowledge_base

CORPUS_DIR = Path(__file__).resolve().parent.parent / "data" / "rag_corpus"


@pytest.fixture
def handler(monkeypatch):
    """The real handler with a configured corpus and a fake RAG API client."""
    h = rag_module.RagEngineHandler()
    h._corpus_name = "projects/p/locations/europe-west3/ragCorpora/1"
    h._initialized = True
    calls = {}

    def retrieve_contexts(*, vertex_rag_store, query):
        calls["corpora"] = vertex_rag_store.rag_corpora
        calls["query"] = (query.text, query.similarity_top_k)
        ctx = SimpleNamespace(text="MCP servers expose tools (Slide 46)", score=0.81,
                              source_display_name="02_tool_use_and_mcp_servers.md",
                              source_uri="gs://b/02.md")
        empty = SimpleNamespace(text=None, score=None, source_display_name=None, source_uri=None)
        return SimpleNamespace(contexts=SimpleNamespace(contexts=[ctx, empty]))

    monkeypatch.setattr(rag_module, "_rag", lambda: SimpleNamespace(retrieve_contexts=retrieve_contexts))
    monkeypatch.setattr("app.context.rag.rag_tools.rag_engine_handler", h)
    return h, calls


@pytest.mark.asyncio
async def test_search_knowledge_base_returns_sources(handler):
    _, calls = handler
    result = await search_knowledge_base("What is an MCP server?", max_results=3)
    assert result["status"] == "success"
    assert result["results"] == [{
        "source": "02_tool_use_and_mcp_servers.md", "source_uri": "gs://b/02.md",
        "score": 0.81, "text": "MCP servers expose tools (Slide 46)",
    }]
    assert calls["corpora"] == ["projects/p/locations/europe-west3/ragCorpora/1"]
    assert calls["query"] == ("What is an MCP server?", 3)


@pytest.mark.asyncio
async def test_max_results_is_clamped(handler):
    _, calls = handler
    await search_knowledge_base("x", max_results=99)
    assert calls["query"][1] == 10


@pytest.mark.asyncio
async def test_unavailable_corpus_is_reported_not_raised(monkeypatch):
    h = rag_module.RagEngineHandler()
    h._initialized, h._corpus_name = True, None
    monkeypatch.setattr("app.context.rag.rag_tools.rag_engine_handler", h)
    result = await search_knowledge_base("anything")
    assert result["status"] == "error"
    assert "not available" in result["error"]


@pytest.mark.asyncio
async def test_empty_query():
    assert (await search_knowledge_base("  "))["status"] == "error"


def test_sample_corpus_covers_all_lectures():
    files = sorted(p.name for p in CORPUS_DIR.glob("*.md"))
    assert len(files) == 5
    text = "\n".join(p.read_text(encoding="utf-8") for p in CORPUS_DIR.glob("*.md"))
    for slide in (1, 46, 63, 113, 126):
        assert f"(Slide {slide})" in text
    assert "![" not in text  # images removed
