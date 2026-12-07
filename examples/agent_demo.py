import asyncio
import json

from dotenv import load_dotenv

load_dotenv()

from agent_runtime.agent import Agent, AgentExecutionError
from agent_runtime.llm.factory import create_llm
from agent_runtime.llm.models import Message
from agent_runtime.llm.openai import OpenAIProvider
from agent_runtime.storage.database import init_db
from agent_runtime.storage.messages import get_session_messages, save_message
from agent_runtime.storage.sessions import create_session, get_or_create_chat
from agent_runtime.tools.models import ToolDefinition
from agent_runtime.tools.registry import ToolRegistry


def calculator(a: float, b: float) -> float:
    return a + b

def divide(a: float, b: float) -> float:
    return a / b


async def main():
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="calculator",
            description="Adds two numbers.",
            parameters={
                "type": "object",
                "properties": {
                    "a": {"type": "number"},
                    "b": {"type": "number"},
                },
                "required": ["a", "b"],
                "additionalProperties": False,
            },
            function=calculator,
        )
    )
    registry.register(
        ToolDefinition(
            name="divide",
            description="Divides a by b.",
            parameters={
                "type": "object",
                "properties": {
                    "a": {"type": "number"},
                    "b": {"type": "number"},
                },
                "required": ["a", "b"],
                "additionalProperties": False,
            },
            function=divide,
        )
    )

    agent = Agent(llm=create_llm(), tools=registry)

    init_db()
    chat_id = get_or_create_chat("demo-user")["chat_id"]
    session_id = create_session(chat_id)["session_id"]

    # user_message = Message(
    #     role="user",
    #     content="Use the calculator to calculate 25 + 4.",
    # )
    user_message = Message(
        role="user",
        content="use the divide tool to divide 10 by 0."
    )
    save_message(chat_id, session_id, user_message)
    messages = [user_message]

    try:
        result = await agent.run(chat_id, session_id, messages)
        print("Final answer:", result.response.content)

        print("\nTrace:")
        for event in result.trace.events:
            print(f"  {event.event_type:<13} {event.duration_ms or 0:>8.1f} ms")

    except AgentExecutionError as e:
        print("Agent failed:", e)
        for event in e.trace.events:
            print(" ", event.event_type, event.error)

    print("\nSaved in SQLite for this session:")
    for message in get_session_messages(session_id):
        print(" ", json.dumps(message.model_dump(exclude_none=True)))


asyncio.run(main())