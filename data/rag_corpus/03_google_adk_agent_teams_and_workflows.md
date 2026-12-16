# Google ADK: agent teams, workflows and A2A

Sample document for the knowledge base (RAG) of the Agentic AI Engine. It explains the
building blocks of the Google Agent Development Kit (ADK), the three kinds of team
workflows, the routing pattern and communication with external agents via the A2A
protocol.

## Building blocks of Google ADK

- **`LlmAgent`** (alias `Agent`): an agent with a language model, `instruction`, `tools`
  and optionally `sub_agents`. With `output_key` its answer is stored in the session
  state; with `output_schema` it returns structured data (a Pydantic model).
- **Tools**: Python functions, built-in tools (e.g. `google_search`), `McpToolset` for MCP
  servers and `AgentTool`, which wraps a whole agent as a tool.
- **`Runner`**: runs an agent or workflow, connects it with the services for sessions,
  memory and artifacts and returns a stream of **events**.
- **Events**: every message, tool call and state change is an event in the session.
  Events also carry data between workflow nodes.
- **Workflow agents** for fixed flows: `SequentialAgent` (one after another),
  `ParallelAgent` (at the same time), `LoopAgent` (repeated until a condition holds).
- **`Workflow`** (package `google.adk.workflow`): a graph of nodes and edges for
  graph-based and dynamic flows.
- **Developer tools**: `adk web` (developer UI), `adk run` (terminal), `adk eval`
  (evaluation with eval sets).

```python
from google.adk.agents import LlmAgent

summarizer = LlmAgent(
    name="summarizer",
    model="gemini-3.5-flash",
    instruction="Summarize the text in at most five bullet points.",
    output_key="last_summary",
)
```

## Three kinds of team workflows

| Kind | Who controls the flow? |
|---|---|
| Collaborative | A coordinator agent uses the language model to decide which sub-agent works when |
| Graph-based | A directed graph with conditions, defined in code, determines the possible paths |
| Dynamic | Ordinary program code calls agents and functions at runtime |

### Collaborative workflow

**Principle**
- Hierarchical team of a **coordinator** and specialized **sub-agents** (`sub_agents`).
- The language model does the orchestration, not a predefined path.
- Each sub-agent has its own instruction, model, tools and a clear responsibility.
- The coordinator breaks tasks down, delegates sub-tasks and combines the results. It
  adapts its approach to intermediate results.

**Execution**
- The coordinator chooses sub-agents based on their capabilities, the request and the
  current state.
- The order only emerges at runtime.
- Sub-agents can work one after another or in parallel and complete their task on their
  own with their own tools.

**Communication**
- Top-down: the coordinator hands over the task and the necessary context.
- Bottom-up: sub-agents return their results to the coordinator.
- Context isolation: sub-agents that run as a self-contained task work in their own
  branch of the session.
- Input and output schemas can define data contracts between agents.
- Sibling agents do not talk to each other directly but through their parent agent.

**Examples**: a refund assistant in customer service with sub-agents for order check,
policies and payout; an agent chain that extracts invoices from emails, checks them and
books them.

### Graph-based workflow

**Principle**
- The flow is defined in code as a **directed graph** with the class `Workflow`.
- Nodes can be agents, deterministic functions, tools, human input (human in the loop)
  or nested workflows.
- A node can have several incoming and outgoing edges.
- All possible paths are defined in advance.

**Execution**
- Edges define dependencies and possible transitions.
- Nodes run one after another or in parallel.
- **Conditional routing**: a node chooses the next path at runtime by emitting an event
  with `route=...`.
- **Synchronization**: a `JoinNode` waits until parallel branches are done and combines
  their results.
- **Loops**: conditional edges can lead back to earlier nodes.

**Communication**
- Data flows as events (`Event(output=...)`) between the nodes.
- The output of a node becomes the input of the following nodes.
- Schemas define data contracts between nodes.
- Through the shared session state, nodes can also share data without a direct edge.
- There is no fixed hierarchy; the graph and the state determine the data exchange.

**Example**: a customer service flow classifies the request, branches by category to
billing, technical support or complaints, and joins the branches again at the end.

### Dynamic workflow

**Principle**
- The flow is written **as program code**, not as a list of edges.
- Nodes can be agents, functions or nested workflows.
- The structure only emerges at runtime; loops, branches and recursion are ordinary
  language constructs.

**Execution**
- Nodes are called with `await ctx.run_node(node, node_input)`.
- Intermediate results decide what runs next.
- Parallelism can be decided at runtime.
- Nodes can in turn orchestrate other nodes.
- **Automatic checkpointing**: completed nodes are recorded. An interrupted workflow
  resumes without repeating successful steps.

**Communication**
- Inputs are passed explicitly to the node via the `node_input` argument.
- The output comes back directly as the return value of `ctx.run_node()`.
- The orchestrating code decides which result goes to which node.
- Schemas secure the data contracts; the session state is available in addition but not
  needed for passing data.

**Examples**: a market research team that starts further research depending on what it
finds; a team for root cause analysis of IT incidents; in this engine the **Concept
Team** (researcher, concept architect, challenger in revision rounds).

```python
from google.adk.workflow import Workflow

async def team_run(ctx, node_input):
    dossier = await ctx.run_node(researcher, node_input)
    concept = await ctx.run_node(architect, dossier)
    review = await ctx.run_node(challenger, concept)
    yield review

team = Workflow(name="concept_team", edges=[("START", team_run)])
```

## Routing pattern

A router selects **exactly one agent per invocation** from a fixed set.

- A routing function written by the developer makes the choice. It can use fixed business
  rules or ask a language model.
- The choice can depend on the input, the invocation context, external state or
  configuration.
- The selected agent handles the invocation alone; a different one can be chosen for the
  next invocation.
- **Failover**: if the selected agent fails before emitting an event, the routing function
  is asked again with the error and chooses an alternative.
- The routing function receives the available agents and the context and returns the name
  of the selected agent, whose events go directly to the caller.
- The candidates do not communicate with each other.

Newer ADK versions provide a dedicated class for this (`RoutedAgent`). Without it, the
pattern can be implemented with a dynamic workflow or your own `BaseAgent`.

## Designing your own agent team

1. Choose a use case that benefits from several roles.
2. Pick the matching kind of workflow: collaborative for open-ended tasks, graph-based for
   known paths, dynamic for complex control logic.
3. Define roles, tools and data contracts, then implement and test.

## Communicating with external agents: A2A

The **Agent2Agent protocol (A2A)** turns isolated agent systems into a **connected,
interoperable network of agents**.

**Core idea**
- Agents communicate across system, platform and organizational boundaries.
- The protocol defines how agents exchange tasks, context and results.
- Every A2A agent describes itself in an **agent card** (JSON at
  `/.well-known/agent-card.json`): name, capabilities, endpoint, authentication.

**Capabilities**
- Interoperability between different frameworks
- Loose coupling without hard system dependencies
- Secure communication with authentication and policies
- Delegation to specialized external agents

**Use cases and benefits**
- Collaboration with agent systems of partners or third parties
- Integrating domain-specific expert agents
- Extending internal teams with external capabilities
- Reusing capabilities; future-proof thanks to a standard

**A2A in Google ADK**
- Expose your own agent as an A2A server: `to_a2a(agent)` creates an ASGI application,
  which can run e.g. in a Docker container.
- Use a remote agent: `RemoteA2aAgent(name=..., agent_card=URL)` acts like a local
  sub-agent in your own team.

In this engine an external **summary critic** reviews the summaries of the summarizer
agent via A2A. It runs as its own container: locally, as a sidecar on Cloud Run or on an
external platform.
