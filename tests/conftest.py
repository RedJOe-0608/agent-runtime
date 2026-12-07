import pytest

from agent_runtime.storage import database
from agent_runtime.storage.database import init_db
from agent_runtime.storage.sessions import create_session, get_or_create_chat


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Every test gets its own empty database file, never the real one."""
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    init_db()


@pytest.fixture
def chat_session():
    chat_id = get_or_create_chat("test-user")["chat_id"]
    session_id = create_session(chat_id)["session_id"]
    return chat_id, session_id