from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

from .database import get_connection


def get_or_create_main_session(user_id: str):
    with closing(get_connection()) as connection:
        with connection:
            # Ensure the user exists.
            connection.execute(
                "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
                (user_id,)
            )

            # Check whether the user already has a main session.
            session = connection.execute(
                "SELECT * FROM sessions WHERE user_id = ?",
                (user_id,)
            ).fetchone()

            if session:
                return dict(session)

            # Create a new main session.
            now = datetime.now(timezone.utc).isoformat()
            session_id = str(uuid4())

            connection.execute(
                """
                INSERT INTO sessions (
                    session_id,
                    user_id,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (session_id, user_id, now, now)
            )

            session = connection.execute(
                "SELECT * FROM sessions WHERE session_id = ?",
                (session_id,)
            ).fetchone()

            return dict(session)