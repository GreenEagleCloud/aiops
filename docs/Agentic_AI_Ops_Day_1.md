# Agentic AI Ops — Day 1

Engineering Agentic AI Systems Across the Full Operational Lifecycle — Ursula Maria Mayer (FHNW, HS 2026)

Converted from `Agentic_AI_Ops_Day_1.pdf` (126 slides). Slides containing diagrams or pictures are embedded as images.

## Contents

- [Intro, Setup and Org](#intro-setup-and-org)
- [Lecture 1: From AI Agents to Agentic AI Systems](#lecture-1-from-ai-agents-to-agentic-ai-systems)
- [Lecture 2: Tool Use and MCP Servers](#lecture-2-tool-use-and-mcp-servers)
- [Lecture 3: Agent Teams and Communication](#lecture-3-agent-teams-and-communication)
- [Lecture 4: Context Engineering & Knowledge Bases](#lecture-4-context-engineering--knowledge-bases)

---

### Agentic AI Ops

<sub>Slide 1</sub>

**Engineering Agentic AI Systems Across the Full Operational Lifecycle**

Ursula Maria Mayer, CEO & Founder, Sciform GmbH

HS 2026

*(Image source: ChatGPT)*

![Slide 1: Agentic AI Ops](Agentic_AI_Ops_Day_1/slide-001.jpg)

### Agenda

<sub>Slide 2</sub>

1. From AI Agents to Agentic AI Systems
2. Tool use and MCP server
3. Agent teams, workflows and internal agent communication
4. Harness engineering, context engineering & knowledge bases
5. Runtimes & backend architecture
6. Deployment & scaling
7. Evaluation

---

# Intro, Setup and Org

<sub>Slide 3</sub>

### Ursula Maria Mayer

<sub>Slide 4</sub>

- 2021-now: AI Lecturer at in various CAS programs
- 2017: CEO & Founder Sciform GmbH, AI & (HPC & QML) Consultant and Entrepreneur
- 2015-2017: AI Consultant
- 2004-2014: Computational Science & HPC Researcher and Entrepreneur
- 2007: MSc. hons. in Computational Science, TUM (ranked first)
- 2005: MSc. ETH in Civil Engineering

CEO & Founder, Sciform GmbH

### Please do the initial setup before Dez 4th

<sub>Slide 5</sub>

- We will build a fully deployable Agentic AI System with UI
- Don’t worry, a large part of the Agentic AI System is already implemented
- Please clone the Python-project from Github: https://github.com/Sciform/agentic-ai-engine-hs-2026
- Follow the ReadMe.md to set everything up
- If the app is running locally, the Welcome-Agent should already be up and ready to chat with you 
- The Welcome-Agent can also help you to prepare further for the lecture.

### Please check your GCP budget alert !!!

<sub>Slide 6</sub>

Source: Chatgpt

![Slide 6: Please check your GCP budget alert !!!](Agentic_AI_Ops_Day_1/slide-006.jpg)

### Current status of Agentic AI

<sub>Slide 7</sub>

- Agentic AI is still rapidly developing.
  - Google ADK was released in April 2025
- Google ADK v2 is evolving quickly, release cycles are often around 1–2 weeks.
- The ecosystem still has relatively little competition.
- Much of the market currently focuses on positioning, speed an extension to latest changes, while production quality is still catching up.
  - Release code can be buggy, and workarounds are often necessary (ADK built-in tools, Dynamic workflows, etc).
  - Some cloud services are still maturing (Vertex AI Memory Bank is built on top of a Vertex AI Agent Engine

### Current status of Agentic AI

<sub>Slide 8</sub>

- Standards such as MCP and A2A are still evolving and may change.
  - It is not guaranteed that these standards are fully or consistently implemented in the corresponding SDKs or agent frameworks
- Nevertheless, many companies had already started building enterprise agentic AI solutions by mid-2025, despite the still limited maturity of the ecosystem.

### Documentation in the Age of Agentic AI

<sub>Slide 9</sub>

- Agentic AI documentation is often
  - Either outdated
    - Outdated description of features
    - New features completely missing
  - Serves as a positioning statement
    - Suggested features are not implemented

**How to find out what is implemented and how it is working ?**

- Clone source code from Github (i.e. google-adk, a2a-sdk)
- Investigate source code together with Claude Code Ask Agent
- Setup your own Code Read Agent
- Double check the output of the Code Read Agent

### Exam modalities

<sub>Slide 10</sub>

- Project:
  - Please finalize all Hands-On task until Jan 3rd 2026
  - The project can be completed individually or in groups of two
  - The project is not graded
- Written exam:
  - Support papers: 2 DIN A4 one-sided
  - **Examined material: module slides and google-adk 2.14.1 and lib versions in pyproject.toml**
  - Duration: 20 min
  - Questions:
    - 50% multiple choice questions and 50% questions requiring written answers.

---

# Lecture 1: From AI Agents to Agentic AI Systems

<sub>Slide 11</sub>

*(Image source: ChatGPT)*

![Slide 11: Lecture 1](Agentic_AI_Ops_Day_1/slide-011.jpg)

### What are AI agents ?

<sub>Slide 12</sub>

![Slide 12: What are AI agents ?](Agentic_AI_Ops_Day_1/slide-012.jpg)

### What are Chatbots ?

<sub>Slide 13</sub>

**Chatbots**

![Slide 13: What are Chatbots ?](Agentic_AI_Ops_Day_1/slide-013.jpg)

### What LLM assistants ?

<sub>Slide 14</sub>

![Slide 14: What LLM assistants ?](Agentic_AI_Ops_Day_1/slide-014.jpg)

### What are AI agents ?

<sub>Slide 15</sub>

> An AI agent is an **autonomous software entity** that **perceives information, reasons about goals, and takes actions** — often **using tools, memory, and planning** — to accomplish tasks on behalf of users.

**AI Agent: Perceive → Reason → Plan → Act → Learn**

### AI agent

<sub>Slide 16</sub>

![Slide 16: AI agent](Agentic_AI_Ops_Day_1/slide-016.jpg)

### AI agent

<sub>Slide 17</sub>

![Slide 17: AI agent](Agentic_AI_Ops_Day_1/slide-017.jpg)

### How about Agentic AI ?

<sub>Slide 18</sub>

https://www.deeplearning.ai/the-batch/issue-253

![Slide 18: How about Agentic AI ?](Agentic_AI_Ops_Day_1/slide-018.jpg)

### What are Agentic AI systems ?

<sub>Slide 19</sub>

> A complete system composed **of multiple AI agents or AI agent teams** – **with varying degrees of autonomy** - together **with tools, memory, workflows, and supporting infrastructure**

### AI agents vs Agentic AI system

<sub>Slide 20</sub>

| Aspect | AI Agent | Agentic AI System |
|---|---|---|
| **Definition** | A single autonomous software entity that can perceive, reason, and act | A complete system composed of one or multiple agents - with varying degrees of autonomy - together with tools, memory, workflows, and supporting infrastructure |
| **Scope** | Individual component | End-to-end architecture |
| **Focus** | Specific role/task | Operational AI ecosystem |
| **Complexity** | Usually smaller and specialized | Often larger and multi-component |
| **Responsibilities** | Executes tasks or sub-tasks | Coordinates complete workflows and business processes |

### AI agent use cases – office/admin

<sub>Slide 21</sub>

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

<sub>Slide 22</sub>

- Customer support workflows – AI agents can automate ticket handling and customer communication.
- Invoice and procurement handling – AI can process invoices and support procurement workflows.
- Routine legal or compliance checks – AI can assist with contract reviews and compliance validation.
- Marketing – AI can support content creation, campaign management, and audience analysis.
- Agentic knowledge management and enterprise search – AI agents can retrieve, summarize, and connect information across enterprise systems and documents.

### Agent chain for email-based invoice processing

<sub>Slide 23</sub>

![Slide 23: Agent chain for email-based invoice processing](Agentic_AI_Ops_Day_1/slide-023.jpg)

### Anthropic – finance agents of Claude Managed Agents

<sub>Slide 24</sub>

**“Finance and operations**

- Valuation reviewer checks valuations against comparables, methodology, and the firm's review standards;
- General ledger reconciler reconciles general ledger accounts and runs net asset value calculations against the books of record;
- Month-end closer runs the close checklist, prepares journal entries, and produces close reports;
- Statement auditor reviews financial statements for consistency, completeness, and audit-readiness;
- KYC screener assembles entity files, reviews source documents, and packages escalations for compliance review.” (Anthropic)

Source: https://www.anthropic.com/news/finance-agents

### Use cases for AI agents – software development

<sub>Slide 25</sub>

**Coding Agents**

- Claude Code – Provides a CLI-based coding agent for terminal-native development workflows as well as a chat-based interface
- GitHub Copilot – Provides coding agents and AI-assisted development via chat-based interfaces

**Software Development Agent Teams**

- BMAD – Framework for orchestrating multiple specialized AI agents across the software development lifecycle.
- **Integrated in Azure DevOps/Jira**
  - Agents can generate tickets, tasks, and work items from specifications.
  - Agents can review code, suggest improvements, identify issues, and support quality assurance before merging during a Pull Request.

### Popular open-source low-code AI agent frameworks

<sub>Slide 26</sub>

| Framework | Agent Architecture & Orchestration | Tools & Context Management | Deployment & Production |
|---|---|---|---|
| **CrewAI** | **Role-based multi-agent** collaboration, task delegation and event-driven flows | Integrated tools, MCP, memory and knowledge sources | Self-hosted or managed via CrewAI AMP Cloud or AWS AgentCore Runtime; workflow persistence and monitoring |
| **OpenAI Agents SDK** | **Lightweight, general-purpose** agent development with dynamic handoffs and agent delegation | Native tool calling, MCP, sessions and guardrails | Self-hosted or managed via AWS AgentCore Runtime; integrated tracing |
| **LlamaIndex** | **Knowledge-centric agents**, multi-agent collaboration and event-driven workflows | Extensive data ingestion, indexing, retrieval and agentic RAG | Self-hosted or managed via LlamaCloud or AWS AgentCore Runtime; managed data and retrieval services |

### Popular open-source Agentic AI frameworks

<sub>Slide 27</sub>

| Framework | Agent Architecture & Orchestration | Tools & Context Management | Deployment & Production |
|---|---|---|---|
| **LangChain / LangGraph** | Highly customizable agent architectures, stateful graph-based and functional workflows | Extensive tool and model integrations, MCP, memory, RAG and explicit state management | Durable execution and checkpointing; LangSmith Agent Server for deployment, LangSmith for tracing, evaluation and monitoring |
| **Microsoft Agent Framework** | Enterprise multi-agent architectures, graph-based workflows and dynamic agent collaboration | MCP, A2A, session management, context providers, middleware and enterprise service integration | Workflow checkpointing and OpenTelemetry integration; optional managed deployment via Foundry Agent Service (Hosted Agents) |
| **Google ADK** | Composable hierarchical and distributed multi-agent architectures; graph-based, dynamic and collaborative workflows | MCP, A2A, dedicated session, state, memory and artifact services | Integrated evaluation, tracing, observability, workflow persistence and checkpointing; managed session, memory and artifact services; support for scalable, distributed agent deployment and enterprise security. |

### Google ADK is Open-Source !!

<sub>Slide 28</sub>

- Google ADK is open-source (https://adk.dev/)
- Google ADK can be deployed everywhere
  - Locally
  - On-premise
  - In every cloud (GCP, AWS, MS Azure, …)
  - In a hybrid on-premise-cloud solution

### Hands-On: Build a simple summarizer AI Agent

<sub>Slide 29</sub>

- Familiarize yourself with the Agentic AI engine
- Familiarize yourself with google-adk
- Learn which “ingredients” are necessary to implement this AI agent with google-adk
- Build a simple AI agent which summarizes texts/documents
- Integrate the file upload button

![Slide 29: Hands-On: Build a simple summarizer AI Agent](Agentic_AI_Ops_Day_1/slide-029.jpg)

---

# Lecture 2: Tool Use and MCP Servers

<sub>Slide 30</sub>

*(Image source: ChatGPT)*

![Slide 30: Lecture 2](Agentic_AI_Ops_Day_1/slide-030.jpg)

## Tools

<sub>Slide 31</sub>

### Tools: from thinking → doing

<sub>Slide 32</sub>

LLM alone = *reasoning*

Agent (LLM) + tools = *reasoning* + *action*

### Tools – what and why ?

<sub>Slide 33</sub>

- **What is a tool ?**
  - A tool is an external capability an agent can call to perform actions beyond text generation (e.g., APIs, databases, calculators, search, code execution)
- **Why agents need tools ?**
  - Access real-world data: Retrieve up-to-date or private information
  - Take actions: Send emails, query systems, trigger workflows
  - Perform precise computations: Go beyond approximate reasoning of LLMs
  - Extend capabilities: Connect to enterprise systems and services such as knowledge bases

### How is a tool discovered and called by an agent ?

<sub>Slide 34</sub>

![Slide 34: How is a tool discovered and called by an agent ?](Agentic_AI_Ops_Day_1/slide-034.jpg)

### Implement tool (Python function) and add to tool dict

<sub>Slide 35</sub>

*Needs to be implemented in app:*

```python
def get_weather(city: str) -> dict:
    """Return current weather for a city."""
    temp = weather_api.get_temp(city)
    sky = weather_api.get_sky(city)
    return {"city": city, "temp_city": temp,
            "sky_city": sky}
```

*Provided by ADK runtime:*

```python
tools_dict = {
    "get_weather": FunctionTool(get_weather),
}
```

### Provide LLM with tool usage prompt and tool schema

<sub>Slide 36</sub>

*Needs to be implemented in app* — **Prio 1 for discovery by LLM**:

```text
# Weather tool
If temperature and sky is relevant to answer a user
query use the weather tool to retrieve this data
```

*Provided by Google-ADK* — **Prio 2 for discovery by LLM**:

```json
{
  "name": "get_weather",
  "description": "Return current weather for a city.",
  "parameters": {
    "type": "object",
    "properties": { "city": { "type": "string" } },
    "required": ["city"]
  }
}
```

### Context construction after user query was sent to agent

<sub>Slide 37</sub>

- Context is constructed including
  - Prompt for tool usage
    - First priority for tool discovery by LLM
  - Tool function declaration is provided as JSON schema to LLM
    - Includes name, description, tool parameters
    - Description is generated from doc-string
    - Second priority for tool discovery by LLM
    - Essential for tool execution
- Tool is discovered by an LLM after a user query has been sent

### LLM discovers tool and sends the ADK runtime a structured function call

<sub>Slide 38</sub>

```json
{
  "function_call": {
    "id": "call-001",
    "name": "get_weather",
    "args": { "city": "Berlin" }
  }
}
```

### Dispatch tool

<sub>Slide 39</sub>

- ADK looks up the function in the tool dict up by name
- ADK calls the function with parameters provided by the LLM

```python
call = {"name": "get_weather", "args": {"city": "Berlin"}}

# tools_dict["get_weather"] -> get_weather
func   = tools_dict[call["name"]]

# {'city': 'Berlin', 'temp_city': 19, 'sky_city': 'cloudy'}
result = func(**call["args"])
```

### ADK returns the result to the LLM

<sub>Slide 40</sub>

- ADK wraps the result into a “function_response” JSON schema
- Depending on LLM-provider instead of “function_response” different key such as “tool”, etc. can be used

```json
{
  "function_response": {
    "id": "call-001",
    "name": "get_weather",
    "response": { "city": "Berlin", "temp_city": 19,
                  "sky_city": "cloudy" }
  }
}
```

### LLM finalizes response to user query

<sub>Slide 41</sub>

- LLM responds with the final answer to the user query: “It's currently 19 °C and cloudy in **Berlin**.”

```json
{
  "role": "model",
  "parts": [
    { "text": "It's currently 19 °C and cloudy in Berlin." }
  ]
}
```

## Tool example: Google Search

<sub>Slide 42</sub>

### Tool for Google Search

<sub>Slide 43</sub>

- **What it is ?**
  - A tool that allows an agent to query the web for real-time information
- **What it enables ?**
  - Access to up-to-date knowledge beyond the model’s training data
  - Retrieval of relevant documents, news, and facts
  - Ability to answer current or unknown questions

### Add Google Search and further Web Tools

<sub>Slide 44</sub>

- Enable web search in for your AI agent
- Add a google_search Tool to your summarizer AI agent
- Understand how tools are implemented in google-adk
- Understand how tools are added to AI agents
- Add url_context Tool and load_web_page Tools and compare functionality

![Slide 44: Add Google Search and further Web Tools](Agentic_AI_Ops_Day_1/slide-044.jpg)

## MCP Servers

<sub>Slide 45</sub>

### MCP server – standardized interface for tools

<sub>Slide 46</sub>

**What are MCP Servers?**

- MCP (Model Context Protocol) servers expose tools, data, and capabilities to AI agents via a standardized interface

- **What they provide ?**
  - Access to APIs, databases, and services
  - Structured context and actions the agent can use
  - A consistent way to integrate external systems

### MCP Server – Standardization for Tools

<sub>Slide 47</sub>

**Why they matter ?**

- Avoid custom, one-off integrations for every tool
- Enable plug-and-play connectivity across ecosystems
- Make agents more modular, scalable, and maintainable

**How agents use them ?**

- Discover available tools via MCP
- Select the right capability
- Call the MCP server
- Use the returned data/action in reasoning

### MCP – Communication Protocol and Transport (version 2026-07-28)

<sub>Slide 48</sub>

Transport: **Streamable HTTP** (JSON-RPC 2.0)

- **MCP Host** (contains the AI Agent and the **MCP Client**) ↔ **MCP Server** (exposes Tools · Resources · Prompts via the **MCP Endpoint** `/mcp`)
- **HTTP POST**: MCP Client → MCP Endpoint — JSON-RPC request
- **HTTP response — Option A**: Single JSON-RPC response
- **OR**
- **HTTP response — Option B**: Server-Sent Events (SSE) — Stream of JSON-RPC messages

Source: https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http

![Slide 48: MCP – Communication Protocol and Transport (version 2026-07-28)](Agentic_AI_Ops_Day_1/slide-048.jpg)

### Add MCP Server – Part I

<sub>Slide 49</sub>

- Search for a suitable API or an existing MCP server that meaningfully extends the functionality of your summarizer agent.
- Option A – API: Design and implement your own MCP server that exposes selected API functionalities as MCP tools.
- Option B – Existing MCP server: Explore its implementation, available tools and configuration. Adapt or extend it if necessary.

![Slide 49: Add MCP Server – Part I](Agentic_AI_Ops_Day_1/slide-049.jpg)

### Add MCP Server – Part II

<sub>Slide 50</sub>

- Create a Dockerfile to containerize and run your MCP server locally, or use an existing hosted MCP server.
- Integrate the MCP server into your summarizer agent
- Adapt the agent's instructions and test its extended functionality with a suitable use case.

![Slide 50: Add MCP Server – Part II](Agentic_AI_Ops_Day_1/slide-050.jpg)

---

# Lecture 3: Agent Teams and Communication

<sub>Slide 51</sub>

*(Image source: ChatGPT)*

![Slide 51: Lecture 3](Agentic_AI_Ops_Day_1/slide-051.jpg)

## Agent Teams

<sub>Slide 52</sub>

### Agent Team Workflows

<sub>Slide 53</sub>

- Collaborative workflows – Agent-driven orchestration in which a coordinator agent dynamically delegates tasks to sub-agents and coordinates their collaboration
- Graph-based workflows – Explicit orchestration of AI agents and deterministic execution nodes through execution graphs with conditional branching
- Dynamic workflows – Programmatic orchestration of AI agents and deterministic execution nodes using full programmatic code logic

## Agent Teams – Collaborative Workflow

<sub>Slide 54</sub>

### Agent chain for email-based invoice processing

<sub>Slide 55</sub>

![Slide 55: Agent chain for email-based invoice processing](Agentic_AI_Ops_Day_1/slide-055.jpg)

### Hierarchical multi-agent system: Customer refund agent

<sub>Slide 56</sub>

![Slide 56: Hierarchical multi-agent system: Customer refund agent](Agentic_AI_Ops_Day_1/slide-056.jpg)

### Collaborative Agent Team

<sub>Slide 57</sub>

**Core principle**

- Agents are organised into a hierarchical team consisting of a coordinator and specialised subagents.
- Orchestration is LLM-driven rather than based on predefined execution paths or explicit programmatic control flow.
- Each subagent has its own instructions, model, tools and responsibilities.
- The coordinator autonomously decomposes complex tasks, delegates subtasks and integrates results.
- The team dynamically adapts its execution strategy to task requirements and intermediate results.

### Collaborative Agent Team

<sub>Slide 58</sub>

**Execution flow**

- LLM-driven orchestration: The coordinator agent autonomously determines which subagents to invoke and when.
- Dynamic task delegation: Tasks are delegated based on agent capabilities, user requests and intermediate results.
- Adaptive execution: The execution sequence emerges at runtime without predefined execution paths.
- Sequential and parallel execution: Subagents can be invoked consecutively or concurrently, depending on their collaboration mode.
- Autonomous task execution: Subagents independently perform delegated tasks using their own instructions, tools and reasoning capabilities.

### Collaborative Agent Team

<sub>Slide 59</sub>

**Communication flow**

- Top-down communication: The coordinator delegates tasks and provides relevant context to subagents.
- Bottom-up communication: Subagents return their results to the coordinator for further reasoning and orchestration.
- Context isolation: Subagents operating in task or single-turn mode execute within separate session branches.
- Structured data exchange: Input and output schemas can define data contracts between agents.
- Coordinator-mediated communication: Information exchange between sibling agents is coordinated through their parent agent rather than through unrestricted peer-to-peer messaging.

## Agent Teams – Graph-based Workflow

<sub>Slide 60</sub>

### Graph-based customer support agent

<sub>Slide 61</sub>

![Slide 61: Graph-based customer support agent](Agentic_AI_Ops_Day_1/slide-061.jpg)

### Graph-based agent workflows

<sub>Slide 62</sub>

**Core principle**

- The workflow is explicitly defined in code as a directed graph using the Workflow class.
- Nodes can represent AI agents, deterministic functions, tools, human input tasks or nested workflows.
- Nodes can have multiple incoming and outgoing edges.
- The possible execution paths are defined in advance.

### Graph-based agent workflows

<sub>Slide 63</sub>

**Execution flow**

- Directed edges: Define execution dependencies and possible transitions between nodes.
- Sequential and parallel execution: Nodes can be executed consecutively or concurrently.
- Conditional routing: Nodes can select outgoing execution paths at runtime using Event(route=...).
- Synchronization: A JoinNode waits for parallel branches to complete and combines their outputs.
- Cyclic execution: Conditional edges can route execution back to previously executed nodes.

### Graph-based agent workflows

<sub>Slide 64</sub>

**Communication flow**

- Event-based data exchange: ADK passes data between nodes through events (Event(output=...)).
- Input/output propagation: The output of a node becomes the input of its downstream nodes.
- Structured data exchange: Input and output schemas define data contracts between nodes.
- Shared session state: Nodes can store and retrieve information independently of direct graph connections.
- No strict agent hierarchy: Data exchange is governed by graph connections and shared state rather than parent–child relationships.

## Agent Teams – Dynamic Workflow

<sub>Slide 65</sub>

### Automated market research agent team

<sub>Slide 66</sub>

![Slide 66: Automated market research agent team](Agentic_AI_Ops_Day_1/slide-066.jpg)

### IT incident root cause analysis agent team

<sub>Slide 67</sub>

![Slide 67: IT incident root cause analysis agent team](Agentic_AI_Ops_Day_1/slide-067.jpg)

### Dynamic agent workflows

<sub>Slide 68</sub>

**Core principle**

- The workflow is defined programmatically rather than through predefined graph edges.
- Nodes can represent AI agents, deterministic functions or nested workflows.
- The execution structure is determined dynamically at runtime.
- Complex orchestration logic can be implemented using native programming language constructs.

### Dynamic agent workflows

<sub>Slide 69</sub>

**Execution flow**

- Dynamic node invocation: Nodes are executed programmatically using ctx.run_node().
- Runtime routing: Intermediate results determine which nodes are executed next.
- Flexible control flow: Supports conditional branching, loops, recursion and dynamically determined parallel execution.
- Nested orchestration: Nodes can orchestrate the execution of other nodes, encapsulating complex workflows.
- Automatic checkpointing: Completed node executions are tracked, allowing interrupted workflows to resume without repeating successfully completed child nodes.

### Dynamic agent workflows

<sub>Slide 70</sub>

**Communication flow**

- Explicit input passing: Data is provided to invoked nodes through the node_input argument.
- Direct output retrieval: The output of a child node is returned directly to the calling node.
- Dynamic data routing: The orchestrating node determines which results are passed to which subsequent nodes.
- Structured data exchange: Input and output schemas define data contracts between nodes.
- Shared session state: State remains available for context sharing but is not required for passing data between nodes.

### Workflows – Key differences

<sub>Slide 71</sub>

- Collaborative workflows: Orchestration through LLM-driven task delegation within an agent team.
- Graph-based workflows: Orchestration through predefined graph structures.
- Dynamic workflows: Orchestration through programmatic control flow.

### RoutedAgent in Google ADK

<sub>Slide 72</sub>

![Slide 72: RoutedAgent in Google ADK](Agentic_AI_Ops_Day_1/slide-072.jpg)

### RoutedAgent in Google ADK

<sub>Slide 73</sub>

**Core principle**

- A RoutedAgent dynamically selects and executes an agent from a predefined set of agents for each invocation.
- Agent selection is controlled by a developer-defined routing function.
- The routing function can implement deterministic business logic or use an LLM for intelligent agent selection.

### RoutedAgent in Google ADK

<sub>Slide 74</sub>

**Execution flow**

- Context-dependent routing: Agent selection can depend on user input, invocation context, external state or configuration.
- Single-agent execution: The selected agent handles the invocation independently.
- Dynamic selection: Different agents can be selected for subsequent invocations.
- Automatic failover: If the selected agent fails before emitting any events, the routing function is invoked again with error context to select an alternative agent.

### RoutedAgent in Google ADK

<sub>Slide 75</sub>

**Communication flow**

- Context access: The routing function receives the available agents and the current invocation context.
- Control transfer: The routing function returns the identifier of the agent to execute.
- Direct event propagation: Events generated by the selected agent are propagated to the caller.
- No inter-agent communication: The routing mechanism itself does not facilitate communication between the candidate agents.

### Design an AI agent team for a use case of your choice

<sub>Slide 76</sub>

- Think about a use case for an agent team
- Design the agent team based on a suitable workflow structure
- Implement the agent team

![Slide 76: Design an AI agent team for a use case of your choice](Agentic_AI_Ops_Day_1/slide-076.jpg)

## Communication with External Agents

<sub>Slide 77</sub>

### Communication with “external” agents via A2A protocol

<sub>Slide 78</sub>

> A2A turns isolated agent systems into a **connected, interoperable network of agents**

### Communication with “external” agents via A2A protocol

<sub>Slide 79</sub>

**Core idea**

- Enables agent-to-agent communication across system boundaries
- Allows integration with external services, platforms, and organizations
- Standardizes how agents exchange tasks, context, and results

**Key capabilities**

- Interoperability across different agent systems
- Decoupled integration (no tight system dependencies)
- Secure communication with authentication and policies
- Task delegation to specialized external agents

### Communication with “external” agents via A2A protocol

<sub>Slide 80</sub>

**Typical use cases**

- Collaborating with partner or third-party agent systems
- Integrating domain-specific expert agents
- Extending internal agent teams with external capabilities

**Benefits**

- Enables ecosystem-level collaboration
- Reuse of specialized capabilities
- Future-proof via standardized communication layer

### Communicate with external agent

<sub>Slide 81</sub>

- Get overview of Python library “A2A”
- Implement an evaluation/critique agent for your summarizer agent as external agent
- Write Dockerfile to run it locally
- Deploy it to HuggingFace
- Add it as evaluation after the summarizer

![Slide 81: Communicate with external agent](Agentic_AI_Ops_Day_1/slide-081.jpg)

---

# Lecture 4: Context Engineering & Knowledge Bases

<sub>Slide 82</sub>

*(Image source: ChatGPT)*

![Slide 82: Lecture 4](Agentic_AI_Ops_Day_1/slide-082.jpg)

## Harness Engineering

<sub>Slide 83</sub>

### What is an agent harness ?

<sub>Slide 84</sub>

**GenAI-model (LLM) + agent harness = Agentic AI system**

### Harness Engineering

<sub>Slide 85</sub>

| Prompt engineering | Context engineering | Harness engineering |
|---|---|---|
| Designing and refining the instructions the GenAI model receives | Selecting, structuring and managing the information the GenAI model receives | Designing, building and managing the infrastructure that enables the GenAI model to perform tasks reliably and secure |

### Prompt engineering

<sub>Slide 86</sub>

> **Designing and refining the instructions the GenAI model receives**

1. **Instructions** - what the model should do
2. **Role / persona** - "You are a financial analyst…"
3. **Tone & style** - formal, casual, brand voice
4. **Task framing** - how the task is stated
5. **Constraints** - rules, limits, “DO NOT…!!"
6. **Output format** - JSON, table, bullet list, …
7. **Examples** - few-shot demonstrations

### Context engineering

<sub>Slide 87</sub>

> **Selecting, structuring and managing the information the GenAI model receives**

1. We have large context windows (10 M tokens for Llama 4 Scout) – why do we context engineering ?
2. GenAI models experience “context rot”
3. Response quality drops quickly for contexts larger than a few 100 to 1000 tokens
4. Large context windows substantially increase inference costs

### Context engineering

<sub>Slide 88</sub>

Diagram: User query → Prompt (query + instructions + tool definition) → **Agent runtime** loop: *LLM – Reason and decide* (choose tool + arguments, or finish) → *Act* (execute tool call) → *Observe* (read tool result, tool result in context) → back to LLM; on finish → Response to user (answer + artifact links).

Tool calls go to: MCP connection (optional tool protocol → internal and external tools, APIs + actions), RAG system (`retrieve(query)`), Memory service (read / write: preferences, history and retained context), Artifact service (store / retrieve: reports, images, code and other outputs), Data and knowledge bases (search / query: documents + data). Tool calls can use MCP or direct integration.

![Slide 88: Context engineering](Agentic_AI_Ops_Day_1/slide-088.jpg)

### Context engineering – context sources

<sub>Slide 89</sub>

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

<sub>Slide 90</sub>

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

<sub>Slide 91</sub>

### Context and context engineering

<sub>Slide 92</sub>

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

<sub>Slide 93</sub>

- Context windows can hold millions of tokens

But:

- Performance degrades quickly with increasing context length
  - Signal-to-noise ratio reduces
  - Attention becomes less effective
  - Long-range dependencies weaken

Source: https://www.trychroma.com/research/context-rot

![Slide 93: Why do we need context engineering ? Context rot !](Agentic_AI_Ops_Day_1/slide-093.jpg)

### Typical context of a textual LLM model

<sub>Slide 94</sub>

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

<sub>Slide 95</sub>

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

<sub>Slide 96</sub>

### Prompt Engineering is still necessary :-)

<sub>Slide 97</sub>

**User prompt**

- The User prompt is identical to the actual text the user writes in the chat window “Please generate a lecture about AI agents”, “Please summarize the provided text”

**System-level instruction**

- “You are a helpful assistant for …”
- Describe the task an agent has to perform as precise and complete as possible with out redundancies
- Provide clear instructions on the output
- Provide examples

## Memory

<sub>Slide 98</sub>

## Short-Term Memory

<sub>Slide 99</sub>

### Short-term memory

<sub>Slide 100</sub>

- Short term memory is available during a single on-going conversation / chat / session

- Short-memory options are
  - session and
  - state

### Session

<sub>Slide 101</sub>

- Container for a single user–agent conversation

- **Chronological list of all interactions**
  - User messages
  - Agent responses
  - Tool actions
- State (see next slide)
- **Activity Tracking**
  - lastUpdateTime : When the last interaction happened

### Session Life Cycle

<sub>Slide 102</sub>

https://adk.dev/sessions/session/#databasesessionservice

![Slide 102: Session Life Cycle](Agentic_AI_Ops_Day_1/slide-102.jpg)

### State

<sub>Slide 103</sub>

- The state acts like the agent's dedicated scratchpad for that specific interaction
- **Data stored as Serializable Key-Value Pairs**

- Personalize Interaction: Remember user preferences mentioned earlier
- Track Task Progress: Keep tabs on steps in a multi-turn process
- Accumulate Information: Build lists or summaries
- Make Informed Decisions: Store flags or values influencing the next response

### Investigate state and session

<sub>Slide 104</sub>

- Save and load state variables
- Log and investigate the session

![Slide 104: Investigate state and session](Agentic_AI_Ops_Day_1/slide-104.jpg)

## Long-Term Memory

<sub>Slide 105</sub>

### Long-term memory

<sub>Slide 106</sub>

- Long-term memory is available beyond a single on-going conversation / chat / session
- Long-term memory is available for the entire life-time of the application, if requested, also after a restart of the application.

- State-of-the-art long-term memory solutions typically include a Memory Bank

## Memory Bank

<sub>Slide 107</sub>

### Why do we need a memory bank ?

<sub>Slide 108</sub>

- **Sessions track the history (events) and temporary (data) for a single on-going conversations**
- But:
  - You would like to start a new conversation (session), but cause the agent “got stuck” (keep repeating the same answers) ?
  - You would like to start a new conversation, because you would like to address a new topic ?
  - And you would like the agent to know your previous conversations (= sessions)
- **The memory bank is for storing important facts from your previous sessions as long-term-memory**

### Long-term personalization

<sub>Slide 109</sub>

- Generate experiences specific for individual users. Memory Bank scopes memories to a particular identity, allowing an agent to remember a user's preferences, history, and key details across multiple sessions.
    - Example: A customer service agent that remembers key information from a user's past support tickets and product preferences without needing to ask again.

### LLM-driven knowledge extraction

<sub>Slide 110</sub>

- Use when you need to automatically identify and persist the most important information from conversations or multimodal content without manual intervention.
  - Example: A research agent that reads a series of technical papers and builds a consolidated memory of key findings, methodologies, and conclusions.

### Dynamic and evolving context

<sub>Slide 111</sub>

- **Use Memory Bank when you need a knowledge source that isn't static.**
- Memory Bank is designed
  - to continuously integrate new information from your agent,
  - refining and updating stored memories as new data becomes available.
- This ensures the context your agent relies on is always current and accurate.
- Comparison with RAG: RAG is a static, external knowledge base, Memory Bank can evolve based on context provided by the agent.

### Overview: User-agent-memory bank interaction

<sub>Slide 112</sub>

Source: https://docs.cloud.google.com/agent-builder/agent-engine/memory-bank/overview?hl=de

![Slide 112: Overview: User-agent-memory bank interaction](Agentic_AI_Ops_Day_1/slide-112.jpg)

### Memory bank functionality for Google’s VertexAIMemoryBank

<sub>Slide 113</sub>

- Generate memories: LLM-generated memories
- Add direct memories: Facts directly stored by the user
- Retrieve memories
  - “PreloadMemory - tool”: retrieve memory always at the beginning of each turn (like a callback)
  - “LoadMemory - tool”: retrieve memory, when your agent decides it is helpful
- Manage memories

### Add memory bank

<sub>Slide 114</sub>

- Implement a memory service based on the VertexAIMemoryBank
- Implement and/or add built-in tools to memorize the session and load the memories into the chat

![Slide 114: Add memory bank](Agentic_AI_Ops_Day_1/slide-114.jpg)

## Artifact Service for Data Sharing and File Handling

<sub>Slide 115</sub>

### Artifact Service

<sub>Slide 116</sub>

- Artifacts are named, versioned binary data objects managed by the Artifact Service
- Enable agents to handle rich data types beyond text (e.g., files, images, audio, binaries)
- **They can be tied to a single session or stored persistently across user sessions**
- Provide structured long-term storage, retrieval, and versioning of large data
- Support complex workflows, where tools and agents exchange and build on artifacts
- Ensure traceability and reproducibility through versioned data management

### Use cases

<sub>Slide 117</sub>

- **Upload user files:** A user uploads a file (e.g., an image for analysis, a document for summarization) through a front-end interface.
- **Generated reports/files:**
  - A tool or agent generates a report (e.g., a PDF analysis, a CSV data export, an image chart).
  - Intermediate summary
  - Final agent work report
  - Learnings for the agent to evolve

### Use cases

<sub>Slide 118</sub>

- **Storing Intermediate Binary Results**
  - An agent performs a complex multi-step process where one step generates intermediate binary data (e.g., audio synthesis, simulation results).

- **Persistent User Data:**
  - Storing user-specific configuration or data that goes beyond key-value state

### Add artifact service

<sub>Slide 119</sub>

- Implement artifact service over Google Cloud Storage
- Implement save artifact tool for markdown and pdf documents
- Add save and load artifact tools to your agent team

![Slide 119: Add artifact service](Agentic_AI_Ops_Day_1/slide-119.jpg)

## RAG System

<sub>Slide 120</sub>

### RAG System

<sub>Slide 121</sub>

- Dynamic and grounded context injection: Enhances prompts with specific knowledge beyond static memory
- Semantic search capability: Finds information by meaning, not just static data
- Improved factual accuracy: Reduces hallucinations by anchoring responses in real documents/data
- Scalable knowledge integration: Works across large document collections

## Open Knowledge Format (OKF)

<sub>Slide 122</sub>

### Open Knowledge Format (OKF)

<sub>Slide 123</sub>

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

<sub>Slide 124</sub>

- Implement Vertex AI Rag Engine
- Add tool to access Vertex AI Rag Engine to agent team
- Add sample corpus suitable for your agent teams

Or

- Implement OFK with a custom tool
- Add sample corpus suitable for your agent teams

![Slide 124: Add RAG or OFK](Agentic_AI_Ops_Day_1/slide-124.jpg)

## Custom Knowledge Base

<sub>Slide 125</sub>

### Every custom knowledge base can be added

<sub>Slide 126</sub>

- Setup your knowledge base with the data / knowledge you want to store
- Implement respective tools and callbacks for
  - generation,
  - storage,
  - retrieval and
  - management of knowledge in your custom knowledge base
- Add these tools and callbacks to the agents, which should use your custom knowledge base
