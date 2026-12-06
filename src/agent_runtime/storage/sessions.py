
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

from .database import get_connection


def get_or_create_chat(user_id: str) -> dict:
    now = datetime.now(timezone.utc).isoformat()

    with closing(get_connection()) as connection:
        with connection:
            connection.execute(
                "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
                (user_id,),
            )

            chat = connection.execute(
                "SELECT * FROM chats WHERE user_id = ?",
                (user_id,),
            ).fetchone()

            if chat:
                return dict(chat)

            chat_id = str(uuid4())

            connection.execute(
                """
                INSERT INTO chats (chat_id, user_id, created_at)
                VALUES (?, ?, ?)
                """,
                (chat_id, user_id, now),
            )

            chat = connection.execute(
                "SELECT * FROM chats WHERE chat_id = ?",
                (chat_id,),
            ).fetchone()

            return dict(chat)


def create_session(chat_id: str) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    session_id = str(uuid4())

    with closing(get_connection()) as connection:
        with connection:
            connection.execute(
                """
                INSERT INTO sessions (
                    session_id,
                    chat_id,
                    started_at
                )
                VALUES (?, ?, ?)
                """,
                (session_id, chat_id, now),
            )

            session = connection.execute(
                "SELECT * FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()

            return dict(session)
