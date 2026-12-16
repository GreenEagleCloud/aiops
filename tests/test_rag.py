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
        ctx = SimpleNamespace(text="MCP servers provide tools", score=0.81,
                              source_display_name="02_tools_and_mcp_servers.md",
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
        "source": "02_tools_and_mcp_servers.md", "source_uri": "gs://b/02.md",
        "score": 0.81, "text": "MCP servers provide tools",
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


def test_sample_corpus_covers_all_topics():
    files = sorted(p.name for p in CORPUS_DIR.glob("*.md"))
    assert files == [
        "01_agentic_ai_systems.md",
        "02_tools_and_mcp_servers.md",
        "03_google_adk_agent_teams_and_workflows.md",
        "04_google_adk_context_and_knowledge.md",
    ]
    text = "\n".join(p.read_text(encoding="utf-8") for p in CORPUS_DIR.glob("*.md"))
    for topic in ("agentic AI system", "Model Context Protocol", "McpToolset", "JoinNode",
                  "ctx.run_node", "Agent2Agent", "Memory Bank", "Artifacts", "RAG"):
        assert topic in text, topic
    # Own sample texts, no excerpts from course slides
    assert "(Slide " not in text
    assert "lecture slides" not in text
    assert "![" not in text


# ── Upload lokaler Dokumente (UI-Endpunkt und Seed-Skript) ──────────────────

class _FakeHandler:
    available = True

    def __init__(self, existing=()):
        self.existing = list(existing)
        self.uploaded = []

    async def list_files(self):
        return [{"name": f"rf/{n}", "display_name": n, "size_bytes": None} for n in self.existing]

    async def upload_file(self, path, display_name):
        self.uploaded.append((Path(path).suffix, Path(path).read_bytes(), display_name))
        return {"status": "ok", "name": f"rf/{display_name}", "display_name": display_name}


def _upload(name: str, data: bytes):
    from io import BytesIO

    from fastapi import UploadFile

    return UploadFile(file=BytesIO(data), filename=name)


@pytest.fixture
def router(monkeypatch):
    from app.api.v1 import agent_router

    fake = _FakeHandler(existing=["schon.md"])
    monkeypatch.setattr(agent_router, "rag_engine_handler", fake)
    return agent_router, fake


@pytest.mark.asyncio
async def test_upload_passes_file_with_its_name_and_type(router):
    module, fake = router
    result = await module.upload_rag_file(_upload("../ordner/Skript Teil 1.PDF", b"%PDF-1.7 ..."))
    assert result["status"] == "ok"
    # Nur der Dateiname zählt, die Endung bleibt für den Parser der RAG Engine erhalten.
    assert fake.uploaded == [(".pdf", b"%PDF-1.7 ...", "Skript Teil 1.PDF")]


@pytest.mark.asyncio
@pytest.mark.parametrize("name, data, status, text", [
    ("bild.png", b"x", "error", "nicht unterstützt"),
    ("leer.md", b"", "error", "leer"),
    ("schon.md", b"# x", "skipped", "schon im Korpus"),
])
async def test_upload_rejects_or_skips(router, name, data, status, text):
    module, fake = router
    result = await module.upload_rag_file(_upload(name, data))
    assert result["status"] == status and text in result["message"]
    assert fake.uploaded == []


@pytest.mark.asyncio
async def test_upload_rejects_files_over_the_limit(router, monkeypatch):
    module, fake = router
    monkeypatch.setattr(module, "MAX_UPLOAD_BYTES", 10)
    result = await module.upload_rag_file(_upload("gross.txt", b"x" * 11))
    assert result["status"] == "error" and fake.uploaded == []


def test_seed_script_collects_supported_files(tmp_path):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "seed_rag_corpus", Path(__file__).resolve().parent.parent / "scripts" / "seed_rag_corpus.py")
    seed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed)

    (tmp_path / "sub").mkdir()
    (tmp_path / "a.pdf").write_bytes(b"%PDF")
    (tmp_path / "sub" / "b.DOCX").write_bytes(b"PK")
    (tmp_path / "bild.png").write_bytes(b"x")          # im Ordner still übergangen
    (tmp_path / "leer.md").write_bytes(b"")
    single = tmp_path / "notiz.toml"
    single.write_text("x")

    files, skipped = seed.collect([tmp_path, single, tmp_path / "fehlt.pdf"])
    assert sorted(f.name for f in files) == ["a.pdf", "b.DOCX"]
    assert any("leer.md" in s for s in skipped)
    assert any("notiz.toml" in s and "nicht unterstützt" in s for s in skipped)
    assert any("fehlt.pdf" in s and "nicht gefunden" in s for s in skipped)
    assert not any("bild.png" in s for s in skipped)


# ── Tier der RagManagedDb (Abbau-Prüfung im Seed-Skript und im README) ──────

@pytest.mark.parametrize(("raw", "tier"), [
    # Echte API-Antwort nach dem Abbau: Modus spanner plus veraltetes Feld oben
    ({"spanner": {"unprovisioned": {}}, "unprovisioned": {}}, "unprovisioned"),
    ({"spanner": {"basic": {}}}, "basic"),
    ({"spanner": {"scaled": {}}}, "scaled"),
    ({"spanner": {}}, "basic"),           # Spanner ohne Tier = Basic
    ({"serverless": {}}, "serverless"),
    ({"unprovisioned": {}}, "unprovisioned"),  # nur veraltetes Feld
    ({}, "?"),
])
def test_managed_db_tier(raw, tier):
    from agentplatform import types
    assert rag_module.managed_db_tier(types.RagManagedDbConfig.model_validate(raw)) == tier


def test_managed_db_tier_without_config():
    assert rag_module.managed_db_tier(None) == "?"
