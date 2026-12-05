# Agentic AI Ops — Day 1: Lecture 4: Context Engineering & Knowledge Bases

Source: lecture slides "Agentic AI Ops — Engineering Agentic AI Systems Across the Full Operational Lifecycle", Ursula Maria Mayer (FHNW, HS 2026), Day 1.

(Slide 82)

## Harness Engineering

(Slide 83)

### What is an agent harness ?

(Slide 84)

**GenAI-model (LLM) + agent harness = Agentic AI system**

### Harness Engineering

(Slide 85)

| Prompt engineering | Context engineering | Harness engineering |
|---|---|---|
| Designing and refining the instructions the GenAI model receives | Selecting, structuring and managing the information the GenAI model receives | Designing, building and managing the infrastructure that enables the GenAI model to perform tasks reliably and secure |

### Prompt engineering

(Slide 86)

> **Designing and refining the instructions the GenAI model receives**

1. **Instructions** - what the model should do
2. **Role / persona** - "You are a financial analyst…"
3. **Tone & style** - formal, casual, brand voice
4. **Task framing** - how the task is stated
5. **Constraints** - rules, limits, “DO NOT…!!"
6. **Output format** - JSON, table, bullet list, …
7. **Examples** - few-shot demonstrations

### Context engineering

(Slide 87)

> **Selecting, structuring and managing the information the GenAI model receives**

1. We have large context windows (10 M tokens for Llama 4 Scout) – why do we context engineering ?
2. GenAI models experience “context rot”
3. Response quality drops quickly for contexts larger than a few 100 to 1000 tokens
4. Large context windows substantially increase inference costs

### Context engineering

(Slide 88)

Diagram: User query → Prompt (query + instructions + tool definition) → **Agent runtime** loop: *LLM – Reason and decide* (choose tool + arguments, or finish) → *Act* (execute tool call) → *Observe* (read tool result, tool result in context) → back to LLM; on finish → Response to user (answer + artifact links).

Tool calls go to: MCP connection (optional tool protocol → internal and external tools, APIs + actions), RAG system (`retrieve(query)`), Memory service (read / write: preferences, history and retained context), Artifact service (store / retrieve: reports, images, code and other outputs), Data and knowledge bases (search / query: documents + data). Tool calls can use MCP or direct integration.

### Context engineering – context sources

(Slide 89)

1. **System prompt entries**
2. **Conversation history** - the entire chat session
3. **Tool definitions** – all context services are accessed through tools
4. **Selection of common context services**
   1. **Memory service** - small facts and snippets retained across conversations
   2. **Artifact service** - reading and writing documents and files
   3. **RAG service** - retrieval from large corpora of unstructured data
   4. **OKF service** - structured knowledge and context
   5. **APIs via MCP servers** - access to external systems and services
   6. Further custom data bases, knowledge bases, and APIs

### Harness engineering

(Slide 90)

1. Agent orchestration and tool integration
2. Prompt and context engineering
3. Cloud infrastructure
4. Monitoring and logging
5. Agent evaluation and testing
6. Guardrails and security
7. Deployment and operation
8. «Maintenance» of the Agentic AI system
9. Agentic AI governance

## Context Engineering

(Slide 91)

### Context and context engineering

(Slide 92)

**What is context ?**

Context is **all information provided to the an LLM model** within its context window

- text,
- images,
- audio,
- or other modalities

that it uses to generate the next output.

**What is context engineering ?**

Context engineering refers to deciding

- **What information** is relevant to enter this limited window and
- **how** it is structured.

### Why do we need context engineering ? Context rot !

(Slide 93)

- Context windows can hold millions of tokens

But:

- Performance degrades quickly with increasing context length
  - Signal-to-noise ratio reduces
  - Attention becomes less effective
  - Long-range dependencies weaken

Source: https://www.trychroma.com/research/context-rot

### Typical context of a textual LLM model

(Slide 94)

- User prompt
- System-level instructions (policies, role)
- Session history (user + model responses)
- Available tools, their descriptions, tool responses
- Short- & long-term memory (user state, past facts)
- Data from artifact files
- OKF structured files
- RAG-retrieved document chunks
- External knowledge snippets (other sources, databases)

### Knowledge bases turn data into usable context

(Slide 95)

**Databases**

- **Store raw, structured data**
- Optimized for storage and retrieval
- Example: transactions, logs, tables

**Knowledge Bases**

- **Store processed, contextualized information**
- **Data is structured for understanding and use**

Often enriched with:

- semantics
- relationships
- embeddings
- metadata

## User and System Prompt

(Slide 96)

### Prompt Engineering is still necessary :-)

(Slide 97)

**User prompt**

- The User prompt is identical to the actual text the user writes in the chat window “Please generate a lecture about AI agents”, “Please summarize the provided text”

**System-level instruction**

- “You are a helpful assistant for …”
- Describe the task an agent has to perform as precise and complete as possible with out redundancies
- Provide clear instructions on the output
- Provide examples

## Memory

(Slide 98)

## Short-Term Memory

(Slide 99)

### Short-term memory

(Slide 100)

- Short term memory is available during a single on-going conversation / chat / session

- Short-memory options are
  - session and
  - state

### Session

(Slide 101)

- Container for a single user–agent conversation

- **Chronological list of all interactions**
  - User messages
  - Agent responses
  - Tool actions
- State (see next slide)
- **Activity Tracking**
  - lastUpdateTime : When the last interaction happened

### Session Life Cycle

(Slide 102)

https://adk.dev/sessions/session/#databasesessionservice

### State

(Slide 103)

- The state acts like the agent's dedicated scratchpad for that specific interaction
- **Data stored as Serializable Key-Value Pairs**

- Personalize Interaction: Remember user preferences mentioned earlier
- Track Task Progress: Keep tabs on steps in a multi-turn process
- Accumulate Information: Build lists or summaries
- Make Informed Decisions: Store flags or values influencing the next response

### Investigate state and session

(Slide 104)

- Save and load state variables
- Log and investigate the session

## Long-Term Memory

(Slide 105)

### Long-term memory

(Slide 106)

- Long-term memory is available beyond a single on-going conversation / chat / session
- Long-term memory is available for the entire life-time of the application, if requested, also after a restart of the application.

- State-of-the-art long-term memory solutions typically include a Memory Bank

## Memory Bank

(Slide 107)

### Why do we need a memory bank ?

(Slide 108)

- **Sessions track the history (events) and temporary (data) for a single on-going conversations**
- But:
  - You would like to start a new conversation (session), but cause the agent “got stuck” (keep repeating the same answers) ?
  - You would like to start a new conversation, because you would like to address a new topic ?
  - And you would like the agent to know your previous conversations (= sessions)
- **The memory bank is for storing important facts from your previous sessions as long-term-memory**

### Long-term personalization

(Slide 109)

- Generate experiences specific for individual users. Memory Bank scopes memories to a particular identity, allowing an agent to remember a user's preferences, history, and key details across multiple sessions.
    - Example: A customer service agent that remembers key information from a user's past support tickets and product preferences without needing to ask again.

### LLM-driven knowledge extraction

(Slide 110)

- Use when you need to automatically identify and persist the most important information from conversations or multimodal content without manual intervention.
  - Example: A research agent that reads a series of technical papers and builds a consolidated memory of key findings, methodologies, and conclusions.

### Dynamic and evolving context

(Slide 111)

- **Use Memory Bank when you need a knowledge source that isn't static.**
- Memory Bank is designed
  - to continuously integrate new information from your agent,
  - refining and updating stored memories as new data becomes available.
- This ensures the context your agent relies on is always current and accurate.
- Comparison with RAG: RAG is a static, external knowledge base, Memory Bank can evolve based on context provided by the agent.

### Overview: User-agent-memory bank interaction

(Slide 112)

Source: https://docs.cloud.google.com/agent-builder/agent-engine/memory-bank/overview?hl=de

### Memory bank functionality for Google’s VertexAIMemoryBank

(Slide 113)

- Generate memories: LLM-generated memories
- Add direct memories: Facts directly stored by the user
- Retrieve memories
  - “PreloadMemory - tool”: retrieve memory always at the beginning of each turn (like a callback)
  - “LoadMemory - tool”: retrieve memory, when your agent decides it is helpful
- Manage memories

### Add memory bank

(Slide 114)

- Implement a memory service based on the VertexAIMemoryBank
- Implement and/or add built-in tools to memorize the session and load the memories into the chat

## Artifact Service for Data Sharing and File Handling

(Slide 115)

### Artifact Service

(Slide 116)

- Artifacts are named, versioned binary data objects managed by the Artifact Service
- Enable agents to handle rich data types beyond text (e.g., files, images, audio, binaries)
- **They can be tied to a single session or stored persistently across user sessions**
- Provide structured long-term storage, retrieval, and versioning of large data
- Support complex workflows, where tools and agents exchange and build on artifacts
- Ensure traceability and reproducibility through versioned data management

### Use cases

(Slide 117)

- **Upload user files:** A user uploads a file (e.g., an image for analysis, a document for summarization) through a front-end interface.
- **Generated reports/files:**
  - A tool or agent generates a report (e.g., a PDF analysis, a CSV data export, an image chart).
  - Intermediate summary
  - Final agent work report
  - Learnings for the agent to evolve

### Use cases

(Slide 118)

- **Storing Intermediate Binary Results**
  - An agent performs a complex multi-step process where one step generates intermediate binary data (e.g., audio synthesis, simulation results).

- **Persistent User Data:**
  - Storing user-specific configuration or data that goes beyond key-value state

### Add artifact service

(Slide 119)

- Implement artifact service over Google Cloud Storage
- Implement save artifact tool for markdown and pdf documents
- Add save and load artifact tools to your agent team

## RAG System

(Slide 120)

### RAG System

(Slide 121)

- Dynamic and grounded context injection: Enhances prompts with specific knowledge beyond static memory
- Semantic search capability: Finds information by meaning, not just static data
- Improved factual accuracy: Reduces hallucinations by anchoring responses in real documents/data
- Scalable knowledge integration: Works across large document collections

## Open Knowledge Format (OKF)

(Slide 122)

### Open Knowledge Format (OKF)

(Slide 123)

- Open standard for representing interconnected, structured domain knowledge.
- Combines Markdown content, YAML metadata and semantic links.
- Enables agent-driven knowledge discovery and progressive context loading.
- Can complement or replace conventional vector-based RAG in suitable use cases.
- OKF can already be integrated into ADK using custom function tools or a custom BaseToolset, no native support yet in ADK

**Advantages**

- No mandatory embeddings or vector database.
- Explicit semantic relationships and knowledge provenance.
- Human-readable, portable and version-controlled knowledge.

### Add RAG or OFK

(Slide 124)

- Implement Vertex AI Rag Engine
- Add tool to access Vertex AI Rag Engine to agent team
- Add sample corpus suitable for your agent teams

Or

- Implement OFK with a custom tool
- Add sample corpus suitable for your agent teams

## Custom Knowledge Base

(Slide 125)

### Every custom knowledge base can be added

(Slide 126)

- Setup your knowledge base with the data / knowledge you want to store
- Implement respective tools and callbacks for
  - generation,
  - storage,
  - retrieval and
  - management of knowledge in your custom knowledge base
- Add these tools and callbacks to the agents, which should use your custom knowledge base
