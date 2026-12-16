# Tools and MCP servers

Sample document for the knowledge base (RAG) of the Agentic AI Engine. It explains how an
agent finds and calls tools, how this works in Google ADK and how MCP servers provide
tools in a standardized way.

## Why agents need tools

A language model alone can only **think**: it produces text. With tools an agent can also
**act**.

- **Language model alone** = reasoning
- **Agent (language model) + tools** = reasoning + action

A **tool** is an external capability an agent can call to do more than produce text: an
API, a database query, a calculator, a web search, code execution.

Tools allow an agent to
- retrieve **current or private data** that is not in the training data,
- take **actions** (send an email, query a system, start a workflow),
- **calculate exactly** instead of only estimating,
- connect **enterprise systems** such as knowledge bases.

## How a tool call works in Google ADK

### 1. Write the tool as a Python function

The application provides the function. Name, type hints and docstring matter, because the
description for the model is generated from them.

```python
def get_exchange_rate(currency: str) -> dict:
    """Return the current exchange rate of a currency against the euro."""
    rate = fx_api.get_rate(currency)
    return {"currency": currency, "rate_eur": rate}
```

The ADK runtime registers each tool under its name, e.g. as
`FunctionTool(get_exchange_rate)`. For an `LlmAgent` you simply pass functions in the
list `tools=[...]`; ADK wraps them automatically.

### 2. Tell the model about the tool

The model learns in two ways when and how to use a tool:

1. **Instruction in the prompt** (most important hint): the agent's instruction says in
   which situations the tool helps, e.g. "When asked about prices in a foreign currency,
   get the rate with `get_exchange_rate`."
2. **Tool schema** (second hint, required for the call): ADK generates a declaration as a
   JSON schema from the function, with name, description (from the docstring) and
   parameters.

```json
{
  "name": "get_exchange_rate",
  "description": "Return the current exchange rate of a currency against the euro.",
  "parameters": {
    "type": "object",
    "properties": { "currency": { "type": "string" } },
    "required": ["currency"]
  }
}
```

### 3. Build the context

When the person sends a request, ADK assembles the context for the model: the instruction
with the tool hints, the conversation history, the request and the tool declarations. Only
now can the model decide whether it needs a tool.

### 4. The model requests a function call

If the model thinks a tool is needed, it does not answer with text but with a structured
function call:

```json
{
  "function_call": {
    "id": "call-001",
    "name": "get_exchange_rate",
    "args": { "currency": "CHF" }
  }
}
```

### 5. ADK executes the tool (dispatch)

ADK looks up the function by its name and calls it with the model's arguments:

```python
call = {"name": "get_exchange_rate", "args": {"currency": "CHF"}}
func = tools_by_name[call["name"]]
result = func(**call["args"])  # {'currency': 'CHF', 'rate_eur': 1.07}
```

### 6. The result goes back to the model

ADK wraps the result as a function response. Depending on the model provider, the key has
a different name (e.g. `function_response` or `tool`).

```json
{
  "function_response": {
    "id": "call-001",
    "name": "get_exchange_rate",
    "response": { "currency": "CHF", "rate_eur": 1.07 }
  }
}
```

### 7. The model writes the answer

With the tool result in its context, the model writes the final answer, e.g. "One Swiss
franc is currently worth 1.07 euros." It can also call further tools before answering.

## Example: web search as a tool

A search tool (in ADK `google_search`) lets the agent query the web in real time. This
gives it knowledge newer than its training data, finds documents, news and facts, and lets
it answer questions about current events.

Related built-in tools in ADK:
- `url_context`: the model reads the content of the given URLs directly.
- `load_web_page`: loads a web page and returns its text as the tool result.

Built-in Gemini tools such as `google_search` cannot be freely mixed with your own
function tools in the same agent. A common pattern is a separate search agent that is
added to another agent as a tool via `AgentTool`.

## MCP servers

### What is MCP?

The **Model Context Protocol (MCP)** is an open standard through which servers provide
tools, data and capabilities to AI agents. An **MCP server** provides three kinds of
building blocks:

- **Tools** – callable functions (actions, queries)
- **Resources** – readable data and context (files, records)
- **Prompts** – prepared prompt templates

### Why MCP?

- No more one-off integration for every tool and every framework
- Plug and play: an MCP server works with every MCP-capable agent
- Agents become more modular, scalable and easier to maintain

How an agent uses an MCP server:
1. Ask the server for the available tools (discovery)
2. Select the right tool
3. Call the server
4. Use the result in further reasoning

### Architecture and transport

- **MCP host**: the application the agent runs in. It contains the **MCP client**.
- **MCP server**: provides tools, resources and prompts via an **MCP endpoint**, usually
  at the path `/mcp`.

The messages follow **JSON-RPC 2.0**. The transport for remote servers is **Streamable
HTTP**:

- The client sends every request as an **HTTP POST** to the MCP endpoint.
- The server either answers with **a single JSON-RPC response** or opens a
  **Server-Sent Events (SSE) stream** over which several JSON-RPC messages flow.

For local servers there is also a transport over standard input and output (stdio): the
host starts the server as a subprocess.

### Adding an MCP server in Google ADK

ADK connects an MCP server via an `McpToolset`. The server's tools then appear like normal
tools of the agent.

```python
from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams

events = McpToolset(
    connection_params=StreamableHTTPConnectionParams(url="http://localhost:8001/mcp"),
    tool_filter=["search_events", "get_event"],  # optional: only show these tools
)

agent = LlmAgent(
    name="assistant",
    model="gemini-3.5-flash",
    instruction="Use the event tools when asked about events.",
    tools=[events],
)
```

### Build your own MCP server or use an existing one

1. Look for a suitable API or an existing MCP server that meaningfully extends the agent.
2. **Own server**: expose selected API functions as MCP tools, e.g. with the Python
   package `mcp` (FastMCP).
   **Existing server**: understand its implementation, tools and configuration and adapt
   them if needed.
3. Package the server in a container (Dockerfile) and start it locally, or use a hosted
   server. On Cloud Run it can run as a sidecar next to the agent.
4. Add the server to the agent, adapt the instruction and test it with a suitable use case.

### MCP and A2A

- **MCP** connects an agent with **tools and data**.
- **A2A** (Agent2Agent) connects **agents with agents** across system boundaries. See
  `03_google_adk_agent_teams_and_workflows.md`.
