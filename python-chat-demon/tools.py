from langchain_core.tools import tool
from langchain_mcp_adapters.client import MultiServerMCPClient

from config import MCP_SSE_URL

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



MCP_CONFIG = {
    "questa-visualizer-service": {
        "url": MCP_SSE_URL,
        "transport": "sse",
    }
}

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

async def create_tool_list ()-> list:
    """Create a list of tools for the agent."""
    #local tools.
    #local_tools = [addition, subtraction, multiplication, division]

    #mcp tools.
    global _mcp_client
    if _mcp_client is None:
        _mcp_client = MultiServerMCPClient(MCP_CONFIG)
    mcp_tools = await _mcp_client.get_tools()

    all_tools = mcp_tools
    return all_tools


if __name__ == "__main__":
    results = invoke_model("What is 2 + 3?")
    print(results)
