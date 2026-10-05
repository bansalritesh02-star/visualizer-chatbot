from dotenv import load_dotenv
import os
load_dotenv()

# Access variables
openai_api_key = os.getenv('OPENAI_API_KEY')
endpoint_url = os.getenv('ENDPOINT_URL')

print(openai_api_key, endpoint_url)

from collections import defaultdict
from fastapi import WebSocket
from langchain.chat_models import init_chat_model
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage
from langchain_core.tools import tool

model = init_chat_model(
    model = "qwen3_coder",
    model_provider="openai",
    temperature=0.0,
    base_url = endpoint_url,
    api_key = openai_api_key
)

@tool
def addition(first: int, second: int) -> str:
    """Add two numbers."""
    return f"The sum of {first} and {second} is {first + second}."

@tool
def subtraction(first: int, second: int) -> str:
    """Subtract two numbers."""
    return f"The difference between {first} and {second} is {first - second}."

@tool
def multiplication(first: int, second: int) -> str:
    """Multiply two numbers."""
    return f"The product of {first} and {second} is {first * second}."

@tool
def division(first: int, second: int) -> str:
    """Divide two numbers."""
    if second == 0:
        return "Error: Division by zero is undefined."
    return f"The quotient of {first} and {second} is {first / second}."

model_with_tools = model.bind_tools([addition, subtraction, multiplication, division])

SYSTEM_PROMPT = SystemMessage(content="You are a helpful assistant. Always format your responses using Markdown: use headings, bullet points, numbered lists, bold, italics, and fenced code blocks where appropriate.")

tool_map = {
    "addition": addition,
    "subtraction": subtraction,
    "multiplication": multiplication,
    "division": division
}

# Session histories: session_id -> list of messages
session_histories: dict[str, list] = defaultdict(lambda: [SYSTEM_PROMPT])








#for streaming
async def invoke_model_stream(websocket: WebSocket, prompt: str,session_id: str):


    messages = session_histories[session_id]
    messages.append(HumanMessage(content=prompt))

    while True:
        gathered = None
        async for chunk in model_with_tools.astream(messages):
            gathered = chunk if gathered is None else (gathered + chunk)

            # Stream text content to client
            if chunk.content:
                await websocket.send_json({"type": "text", "content": chunk.content})

            # Notify client about tool calls as they stream in
            if chunk.tool_call_chunks:
                for tc in chunk.tool_call_chunks:
                    if tc.get("name"):
                        await websocket.send_json({"type": "tool_call", "content": "tool: " + tc["name"]})

        if not gathered:
            break

        messages.append(gathered)

        if gathered:
            print("tool_calls:", gathered.tool_calls)
        if not gathered.tool_calls:
            break  # final text response — exit loop

        for tool_call in gathered.tool_calls:
            tool_name = tool_call["name"]
            tool_instance = tool_map.get(tool_name)
            if tool_instance:
                tool_result = tool_instance.invoke(tool_call)
                print(f"Tool {tool_name} returned: {tool_result}")
                messages.append(tool_result)
            else:
                await websocket.send_json({"type": "error", "content": f"Unknown tool: {tool_name}"})

    await websocket.send_json({"type": "done"})  # after the loop

    return



    #result = await model_with_tools.ainvoke(messages)
    #print(result.tool_calls)  
    #return
    while True:
        full_args = None
        gathered = None
        async for chunk in model_with_tools.astream(messages):
            #Accumulate chunks into a single message
            gathered = chunk if gathered is None else (gathered + chunk) 

            if not hasattr(chunk, 'content_blocks'):
                continue
            for block in chunk.content_blocks:
                # Case A: Model is reasoning/thinking
                if block["type"] == "reasoning" and (reasoning := block.get("reasoning")):
                    await websocket.send_json({"type": "reasoning", "content": reasoning})
                
                # Case B: Model is streaming a tool call fragment
                elif block["type"] == "tool_call_chunk":
                    if name := block.get("name"):
                        print("Received tool call chunk:", name)
                        await websocket.send_json({"type": "tool_call", "content": ("tool: " + name)})
                    elif args:= block.get("args"):
                        print("Received tool call args:", args)
                        full_args = args if full_args is None else (full_args + args)
                        if args == '}':
                            await websocket.send_json({"type": "tool_call", "content": ("args: " + full_args)})
                            print("Received tool call args:", ("args: " + full_args))
                            full_args = None

                # Case C: Model is streaming standard response text
                elif block["type"] == "text":
                    print("Received text block:", block["text"])
                    await websocket.send_json({"type": "text", "content": block["text"]})

        if gathered:
            messages.append(gathered)

            if not gathered.tool_calls:
                break # no tool calls - we're done, exit loop and end stream

            # Execute tool calls and loop back
            if gathered.tool_calls:
                print("3")
                for tool_call in gathered.tool_calls:
                    tool_name = tool_call["name"]
                    tool_instance = tool_map.get(tool_name)
                    if tool_instance:
                        tool_result = tool_instance.invoke(tool_call)
                        print(f"6: Tool {tool_name} returned result: {tool_result}")
                        messages.append(tool_result)
                    else:
                        await websocket.send_json({"type": "error", "content": f"Unknown tool: {tool_name}"})
        
        await websocket.send_json({"type": "done"})

#for non-streaming
def invoke_model(prompt: str) -> str:
    response = model.invoke([SYSTEM_PROMPT, HumanMessage(content=prompt)])
    return response.content

if __name__ == "__main__":
    results = invoke_model("What is in the PDF?")
    print(results)