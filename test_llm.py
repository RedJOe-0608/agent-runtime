import asyncio
from dotenv import load_dotenv

load_dotenv()

from agent_runtime.llm.openai import OpenAIProvider
from agent_runtime.llm.models import Message

def calculator(a: float, b: float) -> float:
    return a + b

async def main():
    llm = OpenAIProvider()

    tools = [
        {
            "type": "function",
            "function": {
                "name": "calculator",
                "description": "Performs basic arithmetic.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "a": {"type": "number"},
                        "b": {"type": "number"}
                    },
                    "required": ["a", "b"],
                    "additionalProperties": False
                },
                "strict": True
            }
        }
    ]

    messages = [
        Message(
            role="user",
            content="What is 25 + 4? Use the calculator tool."
        )
    ]

    response = await llm.generate(messages, tools=tools)

    messages.append(
        Message(
            role="assistant",
            content=response.content,
            tool_calls=response.tool_calls,
        )
    )

    for tool_call in response.tool_calls:
        if tool_call.name == "calculator":
            result = calculator(**tool_call.arguments)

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