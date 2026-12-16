# Knowledge agent — RAG with the Agent Platform RAG Engine

A study assistant that answers questions about the course topics **only from a knowledge base**
and cites its sources. The knowledge base is a corpus in the Agent Platform RAG Engine (formerly
Vertex AI RAG Engine): the sample documents in [data/rag_corpus/](../data/rag_corpus/) plus
anything the user uploads.

| | |
|---|---|
| Code | [app/agent_repo/knowledge_agent/](../app/agent_repo/knowledge_agent/) |
| Tool | [app/context/rag/rag_tools.py](../app/context/rag/rag_tools.py) (`search_knowledge_base`) |
| Corpus management | [app/context/rag/rag_engine_handler.py](../app/context/rag/rag_engine_handler.py) |
| Seeding | [scripts/seed_rag_corpus.py](../scripts/seed_rag_corpus.py) |
| UI | agent **Knowledge** 📚, with the RAG Docs panel (`has_rag`) |

## Architecture

```mermaid
flowchart LR
    U[User question] --> A[knowledge_agent]
    A -- search_knowledge_base(query) --> H[rag_engine_handler]
    H -- retrieveContexts --> C[(RAG corpus<br/>agentic-ai-engineering-rag)]
    C -- top-k chunks + source --> A
    A --> R[Answer with sources]
    P[RAG Docs panel / seed script] -- upload / import / delete --> C
```

### Ingestion

- **Corpus.** `RAG_CORPUS` names an existing corpus. If it is empty, the handler looks for a
  corpus named `agentic-ai-engineering-rag` and creates one on first use.
- **Embedding model.** `RAG_EMBEDDING_MODEL` (default `text-embedding-005`), applied only when
  the corpus is created. RAG Engine does not accept Gemini embedding models yet. The sample
  documents are English, which suits this model; for other languages use
  `text-multilingual-embedding-002`.
- **Chunking.** Fixed length, 1024 tokens with an overlap of 200.
- **File types.** PDF, Markdown, text, HTML, Word, PowerPoint, JSON/JSONL, up to 25 MB per file.
- **Paths in.** `scripts/seed_rag_corpus.py` uploads `data/rag_corpus/`; the RAG Docs panel
  uploads files (`POST /api/v1/rag/upload`), imports from Cloud Storage (`POST /api/v1/rag/import`,
  `gs://...`) and lists or deletes documents.

### Retrieval

`search_knowledge_base(query, max_results=5)` calls `retrieve_contexts` with
`similarity_top_k` (1–10) and returns, per chunk, the source document, its URI, a relevance
score and the text. Errors come back as `{"status": "error", ...}`, so the agent can explain the
problem instead of failing the turn.

### Why not ADK's `VertexAiRagRetrieval`?

For Gemini it registers Gemini's **built-in** retrieval tool. Like `google_search`, that tool
cannot be combined with function tools in one request, and it needs the corpus name when the
agent is built. The own function tool resolves the corpus lazily and also works inside the
[summarizer](summarizer_agent.md), next to its other tools.

## Prompt rules

From [prompt.py](../app/agent_repo/knowledge_agent/prompt.py):

- Search first for every course question, in the language of the documents (English keywords
  for the English samples), at most three searches.
- Answer only from the retrieved passages; general knowledge only on request and labelled as
  such.
- End with the sources: document name and, where the passages show them, section headings or
  page numbers.
- Offer short quiz questions for exam preparation.

## Sample corpus

| File | Topics |
|---|---|
| `01_agentic_ai_systems.md` | agents vs. agentic systems, use cases, frameworks, prompt/context/harness engineering |
| `02_tools_and_mcp_servers.md` | tool calling step by step, built-in tools, MCP, `McpToolset` |
| `03_google_adk_agent_teams_and_workflows.md` | ADK building blocks, collaborative/graph-based/dynamic workflows, routing, A2A |
| `04_google_adk_context_and_knowledge.md` | session, state, Memory Bank, artifacts, RAG, OKF |

These are own sample texts written for this engine. `tests/test_rag.py` checks that they cover
all topics and contain no course slide excerpts.

## Costs and clean-up

The corpus is stored in a RagManagedDb (Spanner). It is billed per project as long as the RAG
Engine tier is `basic` or `scaled`, even without a corpus. See README section 8 for the
clean-up steps; `scripts/seed_rag_corpus.py --delete-corpus` removes the corpus.

Before seeding again after a clean-up, set the tier back to `basic` (README 8.4).
