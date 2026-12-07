import asyncio

import pytest

from agent_runtime.agent import Agent, AgentExecutionError
from agent_runtime.llm.base import BaseLLM
from agent_runtime.llm.models import LLMResponse, Message, ToolCall
from agent_runtime.storage.messages import get_session_messages, save_message
from agent_runtime.tools.models import ToolDefinition
from agent_runtime.tools.registry import ToolRegistry


class FakeLLM(BaseLLM):
    """Returns scripted responses in order and records what it was sent."""

    def __init__(self, responses: list[LLMResponse]):
        self.responses = list(responses)
        self.calls: list[list[Message]] = []

    async def generate(self, messages, tools=None) -> LLMResponse:
        self.calls.append(list(messages))  # copy: the agent keeps appending to the list
        return self.responses.pop(0)


def answer(text: str) -> LLMResponse:
    return LLMResponse(content=text, finish_reason="stop")


def call_tool(name: str, call_id: str = "call_1", **arguments) -> LLMResponse:
    return LLMResponse(
        tool_calls=[ToolCall(id=call_id, name=name, arguments=arguments)],
        finish_reason="tool_calls",
    )


def add(a, b):
    return a + b


def divide(a, b):
    return a / b


async def async_add(a, b):
    await asyncio.sleep(0)
    return a + b


def make_registry() -> ToolRegistry:
    registry = ToolRegistry()
    for function in (add, divide, async_add):
        registry.register(
            ToolDefinition(
                name=function.__name__,
                description=function.__name__,
                parameters={"type": "object"},
                function=function,
            )
        )
    return registry


def run(agent, chat_session, prompt="hi"):
    chat_id, session_id = chat_session
    save_message(chat_id, session_id, Message(role="user", content=prompt))
    return asyncio.run(agent.run(chat_id, session_id))


def test_answer_without_tools(chat_session):
    llm = FakeLLM([answer("hello")])

    result = run(Agent(llm, make_registry()), chat_session)

    assert result.response.content == "hello"
    assert len(llm.calls) == 1


def test_tool_result_is_sent_back_to_model(chat_session):
    llm = FakeLLM([call_tool("add", a=25, b=4), answer("29")])

    run(Agent(llm, make_registry()), chat_session)

    last_message_seen = llm.calls[1][-1]
    assert last_message_seen.role == "tool"
    assert last_message_seen.content == "29"
    assert last_message_seen.tool_call_id == "call_1"


def test_async_tool_is_awaited(chat_session):
    llm = FakeLLM([call_tool("async_add", a=7, b=5), answer("12")])

    run(Agent(llm, make_registry()), chat_session)

    assert llm.calls[1][-1].content == "12"


def test_tool_error_goes_back_to_model(chat_session):
    llm = FakeLLM([call_tool("divide", a=10, b=0), answer("can't divide by zero")])

    result = run(Agent(llm, make_registry()), chat_session)

    assert llm.calls[1][-1].content.startswith("Error: ZeroDivisionError")
    assert any(e.event_type == "tool_error" for e in result.trace.events)


def test_unknown_tool_goes_back_to_model(chat_session):
    llm = FakeLLM([call_tool("does_not_exist"), answer("sorry")])

    run(Agent(llm, make_registry()), chat_session)

    assert "Unknown tool" in llm.calls[1][-1].content


def test_stops_after_max_iterations(chat_session):
    llm = FakeLLM([call_tool("add", call_id=f"call_{i}", a=1, b=1) for i in range(5)])

    with pytest.raises(AgentExecutionError):
        run(Agent(llm, make_registry(), max_iterations=3), chat_session)

    assert len(llm.calls) == 3


def test_every_step_is_saved_in_order(chat_session):
    llm = FakeLLM([call_tool("add", a=1, b=2), answer("3")])

    run(Agent(llm, make_registry()), chat_session)

    _, session_id = chat_session
    roles = [m.role for m in get_session_messages(session_id)]
    assert roles == ["user", "assistant", "tool", "assistant"]


def test_context_is_system_prompt_plus_session_history(chat_session):
    llm = FakeLLM([answer("first reply"), answer("second reply")])
    agent = Agent(llm, make_registry())

    run(agent, chat_session, prompt="first question")
    run(agent, chat_session, prompt="second question")

    seen = [(m.role, m.content) for m in llm.calls[1]]
    assert seen[0][0] == "system"
    assert seen[1:] == [
        ("user", "first question"),
        ("assistant", "first reply"),
        ("user", "second question"),
    ]