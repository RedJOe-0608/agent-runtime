import asyncio
from dotenv import load_dotenv
import json

load_dotenv()

from agent_runtime.llm.openai import OpenAIProvider
from agent_runtime.llm.models import Message
from agent_runtime.tools.models import ToolDefinition
from agent_runtime.tools.registry import ToolRegistry
from agent_runtime.agent import Agent, AgentExecutionError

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
            content="Use the calculator to calculate 25 + 4, then use it again to add the result by 2."
        )
    ]

    try:
        result = await agent.run(messages)

        print("Final answer:", result.response.content)

        print("\nExecution trace:")
        for event in result.trace.events:
            print(json.dumps(event.model_dump(mode="json"), indent=2))

    except AgentExecutionError as e:
        print("Agent failed:", e)

        print("\nExecution trace:")
        for event in e.trace.events:
            print(event.event_type, event.error)


asyncio.run(main())