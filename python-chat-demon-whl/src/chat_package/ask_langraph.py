from dotenv import load_dotenv
import os
load_dotenv()

# Access variables
openai_api_key = os.getenv('OPENAI_API_KEY')
endpoint_url = os.getenv('ENDPOINT_URL')

print(openai_api_key, endpoint_url)

from collections import defaultdict
from typing import Literal
from fastapi import WebSocket
from langchain.chat_models import init_chat_model
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.tools import tool
from langgraph.graph import StateGraph, MessagesState, START, END
from langgraph.prebuilt import ToolNode
from langchain_mcp_adapters.client import MultiServerMCPClient

model_qwen = "qwen3_coder"
model_qwen_36 = "qwen3.6-35B-A3B"
model_gpt_oss = "gpt-oss:120b"

model = init_chat_model(
    model=model_qwen_36,
    model_provider="openai",
    temperature=0.0,
    base_url=endpoint_url,
    api_key=openai_api_key,
)

# ── Tools ──

@tool
def addition(first: int, second: int) -> str:
    """Add two numbers."""
    print("Addition tool called with:", first, second)
    return f"The sum of {first} and {second} is {first + second}."

@tool
def subtraction(first: int, second: int) -> str:
    """Subtract two numbers."""
    print("Subtraction tool called with:", first, second)
    return f"The difference between {first} and {second} is {first - second}."

@tool
def multiplication(first: int, second: int) -> str:
    """Multiply two numbers."""
    print("Multiplication tool called with:", first, second)
    return f"The product of {first} and {second} is {first * second}."

@tool
def division(first: int, second: int) -> str:
    """Divide two numbers."""
    if second == 0:
        return "Error: Division by zero is undefined."
    print("Division tool called with:", first, second)
    return f"The quotient of {first} and {second} is {first / second}."

local_tools = [addition, subtraction, multiplication, division]

MCP_CONFIG = {
    "MCP_ATLASSIAN": {
        "url": "http://orw-rbansal-vm.wv.mentorg.com:9101/mcp/",
        "transport": "streamable_http",
    }
}

SYSTEM_PROMPT = SystemMessage(
    content="You are a helpful assistant. Always format your responses using " \
    "Markdown: use headings, bullet points, numbered lists, bold, italics, " \
    "and fenced code blocks where appropriate. Please tell the tool names used during the conversation." 
)

# ── LangGraph ReAct agent ──

def should_continue(state: MessagesState) -> Literal["tools", "__end__"]:
    """Route to tools if the last message has tool calls, otherwise end."""
    last_message = state["messages"][-1]
    if last_message.tool_calls:
        return "tools"
    return "__end__"


# ── Session histories ──

session_histories: dict[str, list] = defaultdict(lambda: [SYSTEM_PROMPT])

# ── MCP client singleton ──

_mcp_client = None
_mcp_agent = None


def _unwrap_exception(exc: Exception) -> Exception:
    """Return the first nested exception from ExceptionGroup-like wrappers."""
    current: Exception = exc
    while hasattr(current, "exceptions"):
        exceptions = getattr(current, "exceptions")
        if not exceptions:
            break
        first = exceptions[0]
        if not isinstance(first, Exception):
            break
        current = first
    return current

async def build_react_agent_graph_with_mcp():
    """Build the agent with both local tools and MCP tools."""
    global _mcp_client
    global _mcp_agent
    if _mcp_agent is not None:
        return _mcp_agent

    if _mcp_client is None:
        _mcp_client = MultiServerMCPClient(MCP_CONFIG)

    mcp_tools = await _mcp_client.get_tools()
    all_tools = local_tools + mcp_tools
    bound_model = model.bind_tools(all_tools)

    def call_model_with_mcp(state: MessagesState) -> dict:
        response = bound_model.invoke(state["messages"])
        return {"messages": [response]}

    builder = StateGraph(MessagesState)
    builder.add_node("llm", call_model_with_mcp)
    builder.add_node("tools", ToolNode(all_tools))
    builder.add_edge(START, "llm")
    builder.add_conditional_edges("llm", should_continue)
    builder.add_edge("tools", "llm")
    _mcp_agent = builder.compile()
    return _mcp_agent


# ── Streaming (WebSocket) ──

async def invoke_model_stream(websocket: WebSocket, prompt: str, session_id: str):
    messages = session_histories[session_id]
    messages.append(HumanMessage(content=prompt))
    print("here")
    try:
        agent = await build_react_agent_graph_with_mcp()
    except Exception as exc:
        root = _unwrap_exception(exc)
        print(f"MCP tool initialization failed; falling back to local tools: {root}")
        agent = react_agent

    try:
        result = await agent.ainvoke({"messages": messages})
    except Exception as exc:
        root = _unwrap_exception(exc)
        raise RuntimeError(f"Agent invocation failed: {type(root).__name__}: {root}") from root

    session_histories[session_id] = result["messages"]
    final_content = result["messages"][-1].content
    print(final_content)
    await websocket.send_json({"type": "text", "content": final_content})
    await websocket.send_json({"type": "done"})


# ── Non-streaming ──

def invoke_model(prompt: str) -> str:
    result = react_agent.invoke(
        {"messages": [SYSTEM_PROMPT, HumanMessage(content=prompt)]}
    )
    return result["messages"][-1].content


if __name__ == "__main__":
    results = invoke_model("What is 2 + 3?")
    print(results)