from dotenv import load_dotenv
import os
from pathlib import Path

# Explicitly load .env from the script's directory
env_path = Path(__file__).parent / '.env'
load_dotenv(dotenv_path=env_path)

# Access variables
openai_api_key = os.getenv('OPENAI_API_KEY')
endpoint_url = os.getenv('ENDPOINT_URL')

print(openai_api_key, endpoint_url)

from langchain.chat_models import init_chat_model
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.tools import tool


model_qwen = "qwen3_coder"
model_qwen_36 = "qwen3.6-35B-A3B"
model_gpt_oss = "gpt-oss:120b"

model = init_chat_model(
    model = model_gpt_oss,
    model_provider="openai",
    temperature=0.0,
    base_url = endpoint_url,
    api_key = openai_api_key
)

@tool
def addition(first: int, second: int) -> str:
    """Add two numbers."""
    return f"The sum of {first} and {second} is {first + second}."

model_with_tools = model.bind_tools([addition])

SYSTEM_PROMPT = SystemMessage(content="You are a helpful assistant. Always format your responses using Markdown: use headings, bullet points, numbered lists, bold, italics, and fenced code blocks where appropriate.")

def invoke_model(prompt: str) -> str:
    response = model_with_tools.invoke([SYSTEM_PROMPT, HumanMessage(content=prompt)])
    return response.content

if __name__ == "__main__":
    results = invoke_model("What is in the sum of 2 and 3 .?")
    print(results)