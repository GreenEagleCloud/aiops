# Google ADK: context, memory and knowledge bases

Sample document for the knowledge base (RAG) of the Agentic AI Engine. It explains which
services Google ADK uses to manage an agent's context: session and state as short-term
memory, Memory Bank as long-term memory, artifacts for files, as well as RAG, the Open
Knowledge Format and custom knowledge bases.

## Context sources at a glance

1. **System instruction** of the agent
2. **Conversation history** of the current session
3. **Tool definitions**: the agent reaches almost all context services through tools.
4. **Context services**:
   - **Memory service**: small facts and notes across conversations
   - **Artifact service**: reading and writing documents and files
   - **RAG service**: search in large collections of unstructured documents
   - **OKF**: structured, linked domain knowledge
   - **APIs via MCP servers**: access to external systems
   - other custom databases, knowledge bases and APIs

### Database or knowledge base?

| Database | Knowledge base |
|---|---|
| Stores raw, structured data | Stores processed information with its context |
| Optimized for storage and queries | Prepared so that people and models can understand and use it |
| Examples: transactions, logs, tables | Enriched with meaning, relationships, embeddings and metadata |

A knowledge base turns data into **usable context** for agents.

## Short-term memory: session and state

Short-term memory applies to **one ongoing conversation**. ADK provides **session** and
**state** for it.

### Session

A session is the container for one conversation between a person and an agent (or agent
team). It contains
- the **chronological list of all events**: messages of the person, answers of the agent,
  tool calls and their results,
- the **state** of the session,
- administrative data such as `last_update_time` (time of the last interaction).

Lifecycle: the `Runner` gets or creates the session from the `SessionService`, appends
every new event, updates the state and stores everything. Common implementations:

| Service | Storage | Use |
|---|---|---|
| `InMemorySessionService` | Memory | Local development; gone after a restart |
| `DatabaseSessionService` | Relational database (e.g. SQLite, PostgreSQL) | Self-hosted, persistent |
| `VertexAiSessionService` | Managed service of Google Cloud | Production, scales across several instances |

On Cloud Run this engine uses the Vertex service and falls back to the in-memory service
locally.

### State

The state is the agent's **scratchpad** for the ongoing conversation: serializable
**key-value pairs**.

What for?
- Remember preferences the person mentioned earlier in the conversation
- Track progress in multi-step processes
- Collect lists or intermediate results
- Set flags that influence the next answer

How to work with the state in ADK:
- `output_key="last_summary"` on the agent stores its answer automatically.
- Tools read and write via `tool_context.state["key"]`.
- In the instruction, `{key}` inserts the value from the state.
- Prefixes define the scope: without a prefix the value applies to the session, `user:`
  to all sessions of a person, `app:` to the whole application, `temp:` only to the
  current invocation.

## Long-term memory: Memory Bank

Long-term memory **goes beyond individual conversations** and survives restarts of the
application. Modern solutions use a **Memory Bank** for it.

### Why a Memory Bank?

A session only knows its own conversation. Often, however, you want to start over, for
example because the agent got stuck and keeps repeating itself, or because a new topic
comes up. Still, the agent should know what mattered in earlier conversations. The Memory
Bank **stores the important facts from earlier sessions permanently**.

### Strengths

- **Personalization**: memories belong to an identity. A support agent knows a customer's
  earlier tickets and preferences without asking again.
- **Automatic knowledge extraction**: a language model detects the most important
  information in conversations or documents and stores it. A research agent can build a
  condensed memory from many papers this way.
- **Evolving context**: new information keeps flowing in; existing memories are extended,
  corrected or merged.

**Memory Bank or RAG?** RAG searches a rather **static, external** collection of
documents. The Memory Bank **evolves** with what the agent experiences.

### Memory Bank in Google ADK

ADK offers `VertexAiMemoryBankService` (managed service in Google Cloud) and, for tests,
`InMemoryMemoryService`. Functions:

- **Generate memories**: a model extracts facts from a session (`add_session_to_memory`).
- **Direct memories**: facts are stored without extraction.
- **Retrieve**:
  - `PreloadMemoryTool` loads matching memories into the context automatically **at the
    start of every turn** (similar to a callback).
  - `LoadMemoryTool` retrieves memories **when the agent considers it useful**.
- **Manage**: list, change and delete memories.

Implementation: configure a memory service based on the Memory Bank, pass it to the
`Runner` and add tools that write a session to the Memory Bank and load memories into the
chat.

## Artifacts: files and binary data

Artifacts are **named, versioned binary objects** managed by the artifact service.

- They let agents work with files, images, audio and other binary data.
- An artifact belongs to a session or, with the prefix `user:` in the file name,
  permanently to a person across all sessions.
- Every new save creates a new version; this makes results traceable and reproducible.
- Tools and agents can build on each other's artifacts.

**Use cases**
- **Uploaded files**: an image for analysis, a document for summarization
- **Generated results**: PDF report, CSV export, chart, intermediate or final report,
  lessons learned by the agent
- **Binary intermediate results** in multi-step processes (e.g. audio synthesis,
  simulation results)
- **Persistent data of a person** that goes beyond simple key-value pairs

**In ADK**: `InMemoryArtifactService` for local tests, `GcsArtifactService` with Google
Cloud Storage for production. Tools save with
`await tool_context.save_artifact(filename, part)` and load with
`await tool_context.load_artifact(filename)`. In this engine, tools store Markdown and PDF
documents as artifacts.

## RAG: retrieval-augmented generation

A RAG system searches a document collection for text passages (chunks) that match a
request and gives them to the model as context.

- **Targeted, grounded context**: domain knowledge the model does not have is added to the
  prompt when needed.
- **Semantic search**: finds content by meaning, not only by exact words. For this,
  documents are split into chunks and stored as embeddings (vectors).
- **Fewer hallucinations**: answers rely on real documents, which can be cited as sources.
- **Scalable**: works with very large document collections too.

**In this engine**: the knowledge base lives in the Vertex AI RAG Engine. The knowledge
agent searches with the tool `search_knowledge_base` and cites the documents it found as
sources. Documents are uploaded with `scripts/seed_rag_corpus.py` or through the UI.

## Open Knowledge Format (OKF)

OKF is an open standard for **linked, structured domain knowledge**.

- Content in Markdown, metadata in YAML, relationships as semantic links
- Agents explore the knowledge themselves and load context step by step (progressive
  context loading)
- Can complement classic vector RAG or replace it in suitable cases
- Can be added to ADK through custom function tools or a custom `BaseToolset`; there is
  no built-in support yet

**Advantages**
- No embeddings and no vector database required
- Relationships and provenance of the knowledge are recorded explicitly
- Human-readable, portable and versionable (e.g. in Git)

## Custom knowledge bases

Any knowledge base can be connected:

1. Build the knowledge base with the data you need.
2. Write tools and callbacks that **create, store, retrieve and manage** knowledge.
3. Give these tools and callbacks to the agents that should use the knowledge base.
