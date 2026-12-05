import asyncio
from dotenv import load_dotenv
import json

load_dotenv()

from agent_runtime.llm.openai import OpenAIProvider
from agent_runtime.llm.models import Message
from agent_runtime.tools.models import ToolDefinition
from agent_runtime.tools.registry import ToolRegistry
from agent_runtime.agent import Agent, AgentExecutionError
from agent_runtime.storage.database import init_db
from agent_runtime.storage.sessions import get_or_create_main_session
from agent_runtime.storage.messages import save_message, get_messages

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
    
    init_db()

    session = get_or_create_main_session("default")
    session_id = session["session_id"]

    messages = get_messages(session_id)

    user_message = Message(
        role="user",
        content="Use the calculator to calculate 25 + 4.",
    )

    messages.append(user_message)
    save_message(session_id, user_message)

    try:
        result = await agent.run(session_id, messages)

        print("Final answer:", result.response.content)

        print("\nExecution trace:")
        for event in result.trace.events:
            print(json.dumps(event.model_dump(mode="json"), indent=2))

        print("\nPersisted conversation:")

        saved_messages = get_messages(session_id)

        for message in saved_messages:
            print(message.model_dump())

    except AgentExecutionError as e:
        print("Agent failed:", e)

        print("\nExecution trace:")
        for event in e.trace.events:
            print(event.event_type, event.error)


asyncio.run(main())