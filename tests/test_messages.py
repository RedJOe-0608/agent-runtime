from agent_runtime.storage.database import init_db
from agent_runtime.storage.sessions import (
    get_or_create_chat,
    create_session,
)
from agent_runtime.storage.messages import (
    save_message,
    get_session_messages,
    get_chat_messages
)
from agent_runtime.llm.models import Message


init_db()

chat = get_or_create_chat("joe")

session1 = create_session(chat["chat_id"])
session2 = create_session(chat["chat_id"])

messages = [
    (session1, Message(role="user", content="Hey")),
    (session1, Message(role="assistant", content="Hello!")),
    (session2, Message(role="user", content="What is vLLM?")),
    (
        session2,
        Message(
            role="assistant",
            content="vLLM is an inference engine.",
        ),
    ),
]

for session, message in messages:
    message_id = save_message(
        chat["chat_id"],
        session["session_id"],
        message,
    )
    print(f"Saved: {message.role} | {message_id}")


print("\nSession 1 messages:")
for message in get_session_messages(session1["session_id"]):
    print(message.role, message.content)

print("\nSession 2 messages:")
for message in get_session_messages(session2["session_id"]):
    print(message.role, message.content)

print("\nFull chat history:")

for stored_message in get_chat_messages(chat["chat_id"]):
    print(
        stored_message.sequence_number,
        stored_message.session_id,
        stored_message.message.role,
        stored_message.message.content,
    )