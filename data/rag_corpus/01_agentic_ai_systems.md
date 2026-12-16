# Agentic AI systems: fundamentals

Sample document for the knowledge base (RAG) of the Agentic AI Engine. It explains what
AI agents are, how an agentic AI system differs from a single agent, what such systems
are used for and which frameworks exist.

## From chatbot to AI agent

Three stages can be distinguished:

- **Chatbot**: answers inputs in a dialog, usually rule- or script-based or with a single
  language model call. It does not act on its own.
- **LLM assistant**: a large language model (LLM) produces answers, texts or code on
  request. The human stays in control of every step.
- **AI agent**: pursues a goal largely on its own over several steps and uses tools,
  memory and planning to do so.

## What is an AI agent?

An AI agent is an **autonomous software entity** that takes in information, reasons about
goals and takes actions to complete a task on behalf of a person. Typical building blocks
are a language model as the "brain", tools for actions, a memory and instructions.

The working cycle of an agent:

1. **Perceive** – take in inputs, documents, tool results
2. **Reason** – assess the situation and understand the goal
3. **Plan** – choose the next steps and suitable tools
4. **Act** – call tools, produce results
5. **Learn** – evaluate results, update memory, adapt the approach

## What is an agentic AI system?

An agentic AI system is a **complete system** made of one or more agents or agent teams
with **varying degrees of autonomy**. It also includes tools, memory, workflows and the
supporting infrastructure (runtime, data storage, monitoring, security, deployment).

### AI agent and agentic AI system compared

| Aspect | AI agent | Agentic AI system |
|---|---|---|
| What it is | A single autonomous entity that perceives, reasons and acts | A whole system of agents, tools, memory, workflows and infrastructure |
| Scope | One component | End-to-end architecture |
| Focus | One role or task | Operating an AI ecosystem |
| Complexity | Rather small and specialized | Usually large, many components |
| Responsibility | Performs tasks or sub-tasks | Coordinates entire workflows and business processes |

## Use cases

**Office and administration**
- Summarize documents, generate reports and templates
- Create presentations in the company layout
- Schedule meetings and manage calendars
- Work across office applications (emails, spreadsheets, texts), using connectors based on MCP

**Business processes**
- Customer support: classify tickets, prepare answers
- Invoice and procurement processes, e.g. an agent chain that extracts invoices from
  emails, checks them and books them
- Routine legal and compliance checks (contracts, regulations)
- Marketing: content, campaigns, audience analysis
- Knowledge management and enterprise search across many systems
- Finance: review valuations, reconcile accounts, prepare the month-end close, prepare
  KYC (Know Your Customer) checks

**Software development**
- Coding agents in the terminal or in the IDE
- Agent teams along the development lifecycle: break requirements down into tickets,
  generate code, review pull requests, assure quality

## Agent frameworks

**Low-code oriented frameworks**

| Framework | Architecture and orchestration | Tools and context | Operation |
|---|---|---|---|
| CrewAI | Role-based collaboration of several agents, delegation, event-driven flows | Integrated tools, MCP, memory, knowledge sources | Self-hosted or as a managed service |
| OpenAI Agents SDK | Lightweight general-purpose SDK with handoffs between agents | Tool calling, MCP, sessions, guardrails | Self-hosted, built-in tracing |
| LlamaIndex | Knowledge-centric agents, event-driven workflows | Data ingestion, indexing, agentic RAG | Self-hosted or as a managed service |

**Frameworks for complex agentic systems**

| Framework | Architecture and orchestration | Tools and context | Operation |
|---|---|---|---|
| LangChain / LangGraph | Freely designable architectures, stateful graph workflows | Many integrations, MCP, memory, RAG, explicit state | Checkpointing, own agent server, tracing and evaluation |
| Microsoft Agent Framework | Multi-agent architectures for enterprises, graph workflows | MCP, A2A, sessions, context providers, middleware | Checkpointing, OpenTelemetry, optionally hosted |
| Google ADK | Hierarchical and distributed multi-agent systems; collaborative, graph-based and dynamic workflows | MCP, A2A, dedicated services for session, state, memory and artifacts | Evaluation, tracing, checkpointing, managed services, scalable deployment |

### Google ADK is open source

Google's Agent Development Kit (ADK) is open source and not tied to one cloud. An ADK
agent runs locally, in your own data center, in any cloud (GCP, AWS, Azure) or in a
hybrid environment. This engine uses ADK and runs locally as well as on Google Cloud Run.
Details on ADK are in `03_google_adk_agent_teams_and_workflows.md` and
`04_google_adk_context_and_knowledge.md`.

## Harness engineering

A language model alone is not yet an agentic system. Only the environment around the
model, the **agent harness**, turns it into a system that works reliably:

**Language model + agent harness = agentic AI system**

Three disciplines build on each other:

| Discipline | What it is about |
|---|---|
| Prompt engineering | Writing and improving the instructions the model receives |
| Context engineering | Selecting, structuring and managing the information the model sees |
| Harness engineering | Building and operating the infrastructure that lets the model complete tasks reliably and securely |

### Prompt engineering

A good system prompt contains:

1. **Instruction** – what the model should do
2. **Role** – e.g. "You are a financial analyst …"
3. **Tone and style** – formal, casual, brand voice
4. **Task framing** – how the task is stated
5. **Constraints** – rules, limits, prohibitions
6. **Output format** – JSON, table, list
7. **Examples** – few-shot demonstrations

The **user prompt** is the text the person types into the chat. The **system instruction**
describes the agent's task as precisely and completely as possible, without repetition,
defines the output and gives examples.

### Context engineering

Context is everything a language model sees in its context window (text, images, audio,
etc.) to produce the next output. Context engineering decides **which information** goes
into this limited window and **how** it is prepared.

Why, if context windows hold millions of tokens today?
- **Context rot**: answer quality drops as the context grows. The signal-to-noise ratio
  gets worse, the model's attention spreads out, and relations between distant parts
  get lost.
- **Costs**: more tokens in the context mean higher inference costs and longer response
  times.

Typical parts of the context:
- User prompt and system instructions (role, rules)
- Conversation history of the session
- Tool definitions and tool results
- Short- and long-term memory
- Content from artifacts (files)
- Structured knowledge (e.g. in the Open Knowledge Format)
- Text chunks found via RAG
- Other external sources (databases, APIs via MCP)

The agent loop: the model reasons and decides (choose a tool or finish), the runtime
executes the tool call, the result goes back into the context, and the model reasons
again. Once the task is solved, the answer goes to the person together with links to
any artifacts created.

### Building blocks of the harness

1. Orchestration of agents and integration of tools
2. Prompt and context engineering
3. Cloud infrastructure
4. Monitoring and logging
5. Evaluation and testing of agents
6. Guardrails and security
7. Deployment and operation
8. Maintenance of the system over time
9. Governance for agentic AI
