import asyncio
from fastapi import WebSocket
from pathlib import Path
import os
from dotenv import load_dotenv
from config import MCP_SSE_URL
#loading the API Key from the .env file
load_dotenv()
anthropic_api_key = os.getenv("ANTHROPIC_API_KEY")


#get skills directory. This is in the parent directory of the current working directory, named "skills".
skills_dir = (Path.cwd().parent / "skills").resolve()
mcpServers = {
    "questa-visualizer-service": {
        "url": MCP_SSE_URL,
        "type": "sse",
        "tools":["*"]
    }
}

async def create_claude_agent():
    
    pass

async def _invoke_model_stream(agent, prompt: str, session_id: str):

    pass

async def _invoke_model(agent, prompt: str, session_id: str):
    pass

#This function can be called with SSE only
async def invoke_claude_model_stream(agent, prompt: str, session_id: str):
    async for token in _invoke_model_stream(agent, prompt, session_id):
        yield token

#This function can be called with SSE or with Websockets.
async def invoke_claude_model_websocket(websocket: WebSocket, agent, prompt: str, session_id: str):
    result = await _invoke_model(agent, prompt, session_id)
    await websocket.send_json({"type": "text", "content": result})

async def main():
    agent = await create_claude_agent()
    session_id = "cli-session"
    print("Claude chat started. Type 'exit' or 'quit' to stop.")

    while True:
        prompt = input("You: ").strip()
        if not prompt:
            continue
        if prompt.lower() in {"exit", "quit"}:
            print("Bye")
            break

        print("Assistant: ", end="", flush=True)
        result = await _invoke_model(agent, prompt, session_id)
        print(result)
        #async for token in invoke_model_stream(agent, prompt, session_id):
        #    print(token, end="", flush=True)
        print()
    print("Claude Agent invoked successfully.")

if __name__ == "__main__":
    asyncio.run(main())
    
