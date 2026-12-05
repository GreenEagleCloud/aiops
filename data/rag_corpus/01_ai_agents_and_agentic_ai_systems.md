# Agentic AI Ops — Day 1: Lecture 1: From AI Agents to Agentic AI Systems

Source: lecture slides "Agentic AI Ops — Engineering Agentic AI Systems Across the Full Operational Lifecycle", Ursula Maria Mayer (FHNW, HS 2026), Day 1.

(Slide 11)

### What are AI agents ?

(Slide 12)

### What are Chatbots ?

(Slide 13)

**Chatbots**

### What LLM assistants ?

(Slide 14)

### What are AI agents ?

(Slide 15)

> An AI agent is an **autonomous software entity** that **perceives information, reasons about goals, and takes actions** — often **using tools, memory, and planning** — to accomplish tasks on behalf of users.

**AI Agent: Perceive → Reason → Plan → Act → Learn**

### AI agent

(Slide 16)

### AI agent

(Slide 17)

### How about Agentic AI ?

(Slide 18)

https://www.deeplearning.ai/the-batch/issue-253

### What are Agentic AI systems ?

(Slide 19)

> A complete system composed **of multiple AI agents or AI agent teams** – **with varying degrees of autonomy** - together **with tools, memory, workflows, and supporting infrastructure**

### AI agents vs Agentic AI system

(Slide 20)

| Aspect | AI Agent | Agentic AI System |
|---|---|---|
| **Definition** | A single autonomous software entity that can perceive, reason, and act | A complete system composed of one or multiple agents - with varying degrees of autonomy - together with tools, memory, workflows, and supporting infrastructure |
| **Scope** | Individual component | End-to-end architecture |
| **Focus** | Specific role/task | Operational AI ecosystem |
| **Complexity** | Usually smaller and specialized | Often larger and multi-component |
| **Responsibilities** | Executes tasks or sub-tasks | Coordinates complete workflows and business processes |

### AI agent use cases – office/admin

(Slide 21)

**Reporting**

- Document summarization
- Report/template generation
- Image and meme generation
- Presentation generation in company layout

**Scheduling**

- Meeting scheduling
- Calendar management
- Team scheduling (i.e. Azure DevOps)

**Claude Cowork on MS365**

- Accessing and analyzing documents from SharePoint and OneDrive
- Understanding Outlook email threads and meeting context
- Working across Word, Excel, PowerPoint, and Outlook in one continuous workflow
- Supporting agentic workflows and multi-step task execution
- MCP (Model Context Protocol) connectors for tool access and orchestration

### Use cases for AI agents - business

(Slide 22)

- Customer support workflows – AI agents can automate ticket handling and customer communication.
- Invoice and procurement handling – AI can process invoices and support procurement workflows.
- Routine legal or compliance checks – AI can assist with contract reviews and compliance validation.
- Marketing – AI can support content creation, campaign management, and audience analysis.
- Agentic knowledge management and enterprise search – AI agents can retrieve, summarize, and connect information across enterprise systems and documents.

### Agent chain for email-based invoice processing

(Slide 23)

### Anthropic – finance agents of Claude Managed Agents

(Slide 24)

**“Finance and operations**

- Valuation reviewer checks valuations against comparables, methodology, and the firm's review standards;
- General ledger reconciler reconciles general ledger accounts and runs net asset value calculations against the books of record;
- Month-end closer runs the close checklist, prepares journal entries, and produces close reports;
- Statement auditor reviews financial statements for consistency, completeness, and audit-readiness;
- KYC screener assembles entity files, reviews source documents, and packages escalations for compliance review.” (Anthropic)

Source: https://www.anthropic.com/news/finance-agents

### Use cases for AI agents – software development

(Slide 25)

**Coding Agents**

- Claude Code – Provides a CLI-based coding agent for terminal-native development workflows as well as a chat-based interface
- GitHub Copilot – Provides coding agents and AI-assisted development via chat-based interfaces

**Software Development Agent Teams**

- BMAD – Framework for orchestrating multiple specialized AI agents across the software development lifecycle.
- **Integrated in Azure DevOps/Jira**
  - Agents can generate tickets, tasks, and work items from specifications.
  - Agents can review code, suggest improvements, identify issues, and support quality assurance before merging during a Pull Request.

### Popular open-source low-code AI agent frameworks

(Slide 26)

| Framework | Agent Architecture & Orchestration | Tools & Context Management | Deployment & Production |
|---|---|---|---|
| **CrewAI** | **Role-based multi-agent** collaboration, task delegation and event-driven flows | Integrated tools, MCP, memory and knowledge sources | Self-hosted or managed via CrewAI AMP Cloud or AWS AgentCore Runtime; workflow persistence and monitoring |
| **OpenAI Agents SDK** | **Lightweight, general-purpose** agent development with dynamic handoffs and agent delegation | Native tool calling, MCP, sessions and guardrails | Self-hosted or managed via AWS AgentCore Runtime; integrated tracing |
| **LlamaIndex** | **Knowledge-centric agents**, multi-agent collaboration and event-driven workflows | Extensive data ingestion, indexing, retrieval and agentic RAG | Self-hosted or managed via LlamaCloud or AWS AgentCore Runtime; managed data and retrieval services |

### Popular open-source Agentic AI frameworks

(Slide 27)

| Framework | Agent Architecture & Orchestration | Tools & Context Management | Deployment & Production |
|---|---|---|---|
| **LangChain / LangGraph** | Highly customizable agent architectures, stateful graph-based and functional workflows | Extensive tool and model integrations, MCP, memory, RAG and explicit state management | Durable execution and checkpointing; LangSmith Agent Server for deployment, LangSmith for tracing, evaluation and monitoring |
| **Microsoft Agent Framework** | Enterprise multi-agent architectures, graph-based workflows and dynamic agent collaboration | MCP, A2A, session management, context providers, middleware and enterprise service integration | Workflow checkpointing and OpenTelemetry integration; optional managed deployment via Foundry Agent Service (Hosted Agents) |
| **Google ADK** | Composable hierarchical and distributed multi-agent architectures; graph-based, dynamic and collaborative workflows | MCP, A2A, dedicated session, state, memory and artifact services | Integrated evaluation, tracing, observability, workflow persistence and checkpointing; managed session, memory and artifact services; support for scalable, distributed agent deployment and enterprise security. |

### Google ADK is Open-Source !!

(Slide 28)

- Google ADK is open-source (https://adk.dev/)
- Google ADK can be deployed everywhere
  - Locally
  - On-premise
  - In every cloud (GCP, AWS, MS Azure, …)
  - In a hybrid on-premise-cloud solution

### Hands-On: Build a simple summarizer AI Agent

(Slide 29)

- Familiarize yourself with the Agentic AI engine
- Familiarize yourself with google-adk
- Learn which “ingredients” are necessary to implement this AI agent with google-adk
- Build a simple AI agent which summarizes texts/documents
- Integrate the file upload button
