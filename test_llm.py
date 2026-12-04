import asyncio
from dotenv import load_dotenv

load_dotenv()

from agent_runtime.llm.openai import OpenAIProvider
from agent_runtime.llm.models import Message
from agent_runtime.tools.models import ToolDefinition
from agent_runtime.tools.registry import ToolRegistry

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
    
    messages = [
        Message(
            role="user",
            content="What is 25 + 4? Use the calculator tool."
        )
    ]

    tools = registry.get_definitions()

    response = await llm.generate(messages, tools=tools)

    messages.append(
        Message(
            role="assistant",
            content=response.content,
            tool_calls=response.tool_calls,
        )
    )

    for tool_call in response.tool_calls:
        result = registry.execute(tool_call)

        messages.append(
            Message(
                role="tool",
                content=str(result),
                tool_call_id=tool_call.id,
            )
        )

    final_response = await llm.generate(
        messages,
        tools=tools,
    )

    print("Final answer:", final_response.content)


asyncio.run(main())