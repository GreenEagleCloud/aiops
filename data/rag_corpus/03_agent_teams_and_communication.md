# Agentic AI Ops — Day 1: Lecture 3: Agent Teams and Communication

Source: lecture slides "Agentic AI Ops — Engineering Agentic AI Systems Across the Full Operational Lifecycle", Ursula Maria Mayer (FHNW, HS 2026), Day 1.

(Slide 51)

## Agent Teams

(Slide 52)

### Agent Team Workflows

(Slide 53)

- Collaborative workflows – Agent-driven orchestration in which a coordinator agent dynamically delegates tasks to sub-agents and coordinates their collaboration
- Graph-based workflows – Explicit orchestration of AI agents and deterministic execution nodes through execution graphs with conditional branching
- Dynamic workflows – Programmatic orchestration of AI agents and deterministic execution nodes using full programmatic code logic

## Agent Teams – Collaborative Workflow

(Slide 54)

### Agent chain for email-based invoice processing

(Slide 55)

### Hierarchical multi-agent system: Customer refund agent

(Slide 56)

### Collaborative Agent Team

(Slide 57)

**Core principle**

- Agents are organised into a hierarchical team consisting of a coordinator and specialised subagents.
- Orchestration is LLM-driven rather than based on predefined execution paths or explicit programmatic control flow.
- Each subagent has its own instructions, model, tools and responsibilities.
- The coordinator autonomously decomposes complex tasks, delegates subtasks and integrates results.
- The team dynamically adapts its execution strategy to task requirements and intermediate results.

### Collaborative Agent Team

(Slide 58)

**Execution flow**

- LLM-driven orchestration: The coordinator agent autonomously determines which subagents to invoke and when.
- Dynamic task delegation: Tasks are delegated based on agent capabilities, user requests and intermediate results.
- Adaptive execution: The execution sequence emerges at runtime without predefined execution paths.
- Sequential and parallel execution: Subagents can be invoked consecutively or concurrently, depending on their collaboration mode.
- Autonomous task execution: Subagents independently perform delegated tasks using their own instructions, tools and reasoning capabilities.

### Collaborative Agent Team

(Slide 59)

**Communication flow**

- Top-down communication: The coordinator delegates tasks and provides relevant context to subagents.
- Bottom-up communication: Subagents return their results to the coordinator for further reasoning and orchestration.
- Context isolation: Subagents operating in task or single-turn mode execute within separate session branches.
- Structured data exchange: Input and output schemas can define data contracts between agents.
- Coordinator-mediated communication: Information exchange between sibling agents is coordinated through their parent agent rather than through unrestricted peer-to-peer messaging.

## Agent Teams – Graph-based Workflow

(Slide 60)

### Graph-based customer support agent

(Slide 61)

### Graph-based agent workflows

(Slide 62)

**Core principle**

- The workflow is explicitly defined in code as a directed graph using the Workflow class.
- Nodes can represent AI agents, deterministic functions, tools, human input tasks or nested workflows.
- Nodes can have multiple incoming and outgoing edges.
- The possible execution paths are defined in advance.

### Graph-based agent workflows

(Slide 63)

**Execution flow**

- Directed edges: Define execution dependencies and possible transitions between nodes.
- Sequential and parallel execution: Nodes can be executed consecutively or concurrently.
- Conditional routing: Nodes can select outgoing execution paths at runtime using Event(route=...).
- Synchronization: A JoinNode waits for parallel branches to complete and combines their outputs.
- Cyclic execution: Conditional edges can route execution back to previously executed nodes.

### Graph-based agent workflows

(Slide 64)

**Communication flow**

- Event-based data exchange: ADK passes data between nodes through events (Event(output=...)).
- Input/output propagation: The output of a node becomes the input of its downstream nodes.
- Structured data exchange: Input and output schemas define data contracts between nodes.
- Shared session state: Nodes can store and retrieve information independently of direct graph connections.
- No strict agent hierarchy: Data exchange is governed by graph connections and shared state rather than parent–child relationships.

## Agent Teams – Dynamic Workflow

(Slide 65)

### Automated market research agent team

(Slide 66)

### IT incident root cause analysis agent team

(Slide 67)

### Dynamic agent workflows

(Slide 68)

**Core principle**

- The workflow is defined programmatically rather than through predefined graph edges.
- Nodes can represent AI agents, deterministic functions or nested workflows.
- The execution structure is determined dynamically at runtime.
- Complex orchestration logic can be implemented using native programming language constructs.

### Dynamic agent workflows

(Slide 69)

**Execution flow**

- Dynamic node invocation: Nodes are executed programmatically using ctx.run_node().
- Runtime routing: Intermediate results determine which nodes are executed next.
- Flexible control flow: Supports conditional branching, loops, recursion and dynamically determined parallel execution.
- Nested orchestration: Nodes can orchestrate the execution of other nodes, encapsulating complex workflows.
- Automatic checkpointing: Completed node executions are tracked, allowing interrupted workflows to resume without repeating successfully completed child nodes.

### Dynamic agent workflows

(Slide 70)

**Communication flow**

- Explicit input passing: Data is provided to invoked nodes through the node_input argument.
- Direct output retrieval: The output of a child node is returned directly to the calling node.
- Dynamic data routing: The orchestrating node determines which results are passed to which subsequent nodes.
- Structured data exchange: Input and output schemas define data contracts between nodes.
- Shared session state: State remains available for context sharing but is not required for passing data between nodes.

### Workflows – Key differences

(Slide 71)

- Collaborative workflows: Orchestration through LLM-driven task delegation within an agent team.
- Graph-based workflows: Orchestration through predefined graph structures.
- Dynamic workflows: Orchestration through programmatic control flow.

### RoutedAgent in Google ADK

(Slide 72)

### RoutedAgent in Google ADK

(Slide 73)

**Core principle**

- A RoutedAgent dynamically selects and executes an agent from a predefined set of agents for each invocation.
- Agent selection is controlled by a developer-defined routing function.
- The routing function can implement deterministic business logic or use an LLM for intelligent agent selection.

### RoutedAgent in Google ADK

(Slide 74)

**Execution flow**

- Context-dependent routing: Agent selection can depend on user input, invocation context, external state or configuration.
- Single-agent execution: The selected agent handles the invocation independently.
- Dynamic selection: Different agents can be selected for subsequent invocations.
- Automatic failover: If the selected agent fails before emitting any events, the routing function is invoked again with error context to select an alternative agent.

### RoutedAgent in Google ADK

(Slide 75)

**Communication flow**

- Context access: The routing function receives the available agents and the current invocation context.
- Control transfer: The routing function returns the identifier of the agent to execute.
- Direct event propagation: Events generated by the selected agent are propagated to the caller.
- No inter-agent communication: The routing mechanism itself does not facilitate communication between the candidate agents.

### Design an AI agent team for a use case of your choice

(Slide 76)

- Think about a use case for an agent team
- Design the agent team based on a suitable workflow structure
- Implement the agent team

## Communication with External Agents

(Slide 77)

### Communication with “external” agents via A2A protocol

(Slide 78)

> A2A turns isolated agent systems into a **connected, interoperable network of agents**

### Communication with “external” agents via A2A protocol

(Slide 79)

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

(Slide 80)

**Typical use cases**

- Collaborating with partner or third-party agent systems
- Integrating domain-specific expert agents
- Extending internal agent teams with external capabilities

**Benefits**

- Enables ecosystem-level collaboration
- Reuse of specialized capabilities
- Future-proof via standardized communication layer

### Communicate with external agent

(Slide 81)

- Get overview of Python library “A2A”
- Implement an evaluation/critique agent for your summarizer agent as external agent
- Write Dockerfile to run it locally
- Deploy it to HuggingFace
- Add it as evaluation after the summarizer
