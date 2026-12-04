import asyncio
from dotenv import load_dotenv

load_dotenv()

from agent_runtime.llm.openai import OpenAIProvider
from agent_runtime.llm.models import Message
from agent_runtime.tools.models import ToolDefinition
from agent_runtime.tools.registry import ToolRegistry
from agent_runtime.agent import Agent

def calculator(a: float, b: float) -> float:
    return a + b

async def main():
    llm = OpenAIProvider()

    registry = ToolRegistry()

    calculator_tool = ToolDefinition(
        name="calculator",
        description="Performs basic arithmetic.",
        parameters={
            "type": "object",
            "properties": {
                "a" : {"type": "number"},
                "b" : {"type" : "number"}
            },
            "required" : ["a", "b"],
            "additionalProperties": False
        },
        function=calculator
    )

    registry.register(calculator_tool)

    agent = Agent(
        llm=llm,
        tools=registry
    )
    
    messages = [
        Message(
            role="user",
            content="What is 25 + 4? Use the calculator tool."
        )
    ]

    response = await agent.run(
        messages=messages
    )

    print("Final answer:", response.content)


asyncio.run(main())