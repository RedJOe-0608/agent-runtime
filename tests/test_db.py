from agent_runtime.storage.database import init_db
from agent_runtime.storage.sessions import (
    get_or_create_chat,
    create_session,
)

init_db()

chat1 = get_or_create_chat("joe")
chat2 = get_or_create_chat("joe")

session1 = create_session(chat1["chat_id"])
session2 = create_session(chat1["chat_id"])

print("Same chat:", chat1["chat_id"] == chat2["chat_id"])
print("Different sessions:", session1["session_id"] != session2["session_id"])