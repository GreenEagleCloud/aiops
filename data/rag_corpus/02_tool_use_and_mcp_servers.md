# Agentic AI Ops — Day 1: Lecture 2: Tool Use and MCP Servers

Source: lecture slides "Agentic AI Ops — Engineering Agentic AI Systems Across the Full Operational Lifecycle", Ursula Maria Mayer (FHNW, HS 2026), Day 1.

(Slide 30)

## Tools

(Slide 31)

### Tools: from thinking → doing

(Slide 32)

LLM alone = *reasoning*

Agent (LLM) + tools = *reasoning* + *action*

### Tools – what and why ?

(Slide 33)

- **What is a tool ?**
  - A tool is an external capability an agent can call to perform actions beyond text generation (e.g., APIs, databases, calculators, search, code execution)
- **Why agents need tools ?**
  - Access real-world data: Retrieve up-to-date or private information
  - Take actions: Send emails, query systems, trigger workflows
  - Perform precise computations: Go beyond approximate reasoning of LLMs
  - Extend capabilities: Connect to enterprise systems and services such as knowledge bases

### How is a tool discovered and called by an agent ?

(Slide 34)

### Implement tool (Python function) and add to tool dict

(Slide 35)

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

(Slide 36)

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

(Slide 37)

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

(Slide 38)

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

(Slide 39)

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

(Slide 40)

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

(Slide 41)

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

(Slide 42)

### Tool for Google Search

(Slide 43)

- **What it is ?**
  - A tool that allows an agent to query the web for real-time information
- **What it enables ?**
  - Access to up-to-date knowledge beyond the model’s training data
  - Retrieval of relevant documents, news, and facts
  - Ability to answer current or unknown questions

### Add Google Search and further Web Tools

(Slide 44)

- Enable web search in for your AI agent
- Add a google_search Tool to your summarizer AI agent
- Understand how tools are implemented in google-adk
- Understand how tools are added to AI agents
- Add url_context Tool and load_web_page Tools and compare functionality

## MCP Servers

(Slide 45)

### MCP server – standardized interface for tools

(Slide 46)

**What are MCP Servers?**

- MCP (Model Context Protocol) servers expose tools, data, and capabilities to AI agents via a standardized interface

- **What they provide ?**
  - Access to APIs, databases, and services
  - Structured context and actions the agent can use
  - A consistent way to integrate external systems

### MCP Server – Standardization for Tools

(Slide 47)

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

(Slide 48)

Transport: **Streamable HTTP** (JSON-RPC 2.0)

- **MCP Host** (contains the AI Agent and the **MCP Client**) ↔ **MCP Server** (exposes Tools · Resources · Prompts via the **MCP Endpoint** `/mcp`)
- **HTTP POST**: MCP Client → MCP Endpoint — JSON-RPC request
- **HTTP response — Option A**: Single JSON-RPC response
- **OR**
- **HTTP response — Option B**: Server-Sent Events (SSE) — Stream of JSON-RPC messages

Source: https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http

### Add MCP Server – Part I

(Slide 49)

- Search for a suitable API or an existing MCP server that meaningfully extends the functionality of your summarizer agent.
- Option A – API: Design and implement your own MCP server that exposes selected API functionalities as MCP tools.
- Option B – Existing MCP server: Explore its implementation, available tools and configuration. Adapt or extend it if necessary.

### Add MCP Server – Part II

(Slide 50)

- Create a Dockerfile to containerize and run your MCP server locally, or use an existing hosted MCP server.
- Integrate the MCP server into your summarizer agent
- Adapt the agent's instructions and test its extended functionality with a suitable use case.
