from agent_runtime.llm.models import Message, ToolCall
from agent_runtime.storage.messages import (
    get_chat_messages,
    get_session_messages,
    save_message,
)
from agent_runtime.storage.sessions import create_session, get_or_create_chat


def test_one_chat_per_user():
    first = get_or_create_chat("joe")
    second = get_or_create_chat("joe")

    assert first["chat_id"] == second["chat_id"]


def test_messages_are_numbered_per_chat_across_sessions():
    chat_id = get_or_create_chat("joe")["chat_id"]
    session1 = create_session(chat_id)["session_id"]
    session2 = create_session(chat_id)["session_id"]

    save_message(chat_id, session1, Message(role="user", content="Hey"))
    save_message(chat_id, session1, Message(role="assistant", content="Hello!"))
    save_message(chat_id, session2, Message(role="user", content="What is vLLM?"))

    assert [m.content for m in get_session_messages(session1)] == ["Hey", "Hello!"]
    assert [m.content for m in get_session_messages(session2)] == ["What is vLLM?"]

    history = get_chat_messages(chat_id)
    assert [m.sequence_number for m in history] == [1, 2, 3]
    assert [m.session_id for m in history] == [session1, session1, session2]


def test_tool_calls_survive_a_round_trip():
    chat_id = get_or_create_chat("joe")["chat_id"]
    session_id = create_session(chat_id)["session_id"]
    original = Message(
        role="assistant",
        tool_calls=[ToolCall(id="call_1", name="add", arguments={"a": 1, "b": 2})],
    )

    save_message(chat_id, session_id, original)

    assert get_session_messages(session_id) == [original]
