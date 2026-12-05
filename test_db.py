from agent_runtime.storage.database import init_db
from agent_runtime.storage.sessions import get_or_create_main_session

init_db()

session1 = get_or_create_main_session("default")
session2 = get_or_create_main_session("default")

print(session1)
print(session2)

assert session1["session_id"] == session2["session_id"]

print("Session persistence test passed!")