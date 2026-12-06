import json
from datetime import datetime, timezone
from uuid import uuid4
from contextlib import closing
from agent_runtime.storage.models import StoredMessage
from .database import get_connection
from agent_runtime.llm.models import Message

def _row_to_message(row) -> Message:
    return Message(
        role=row["role"],
        content=row["content"],
        tool_calls=json.loads(row["tool_calls"] or "[]"),
        tool_call_id=row["tool_call_id"],
    )

def save_message(chat_id: str, session_id: str, message: Message) -> str:
    now = datetime.now(timezone.utc).isoformat()
    message_id = str(uuid4())

    tool_calls = json.dumps(
        [
            tool_call.model_dump()
            for tool_call in (message.tool_calls or [])
        ]
    )

    with closing(get_connection()) as connection:
        connection.execute("BEGIN IMMEDIATE")

        try:
            sequence_number = connection.execute(
                """
                SELECT COALESCE(MAX(sequence_number), 0) + 1
                FROM messages
                WHERE chat_id = ?
                """,
                (chat_id,),
            ).fetchone()[0]

            connection.execute(
                """
                INSERT INTO messages (
                    message_id,
                    chat_id,
                    session_id,
                    sequence_number,
                    role,
                    content,
                    tool_calls,
                    tool_call_id,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    chat_id,
                    session_id,
                    sequence_number,
                    message.role,
                    message.content,
                    tool_calls,
                    message.tool_call_id,
                    now,
                ),
            )

            connection.commit()

        except Exception:
            connection.rollback()
            raise

    return message_id

def get_session_messages(session_id: str) -> list[Message]:
    with closing(get_connection()) as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM messages
            WHERE session_id = ?
            ORDER BY sequence_number
            """,
            (session_id,),
        ).fetchall()

    return [
        _row_to_message(row)
        for row in rows
    ]

def get_chat_messages(chat_id: str) -> list[Message]:
    with closing(get_connection()) as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM messages
            WHERE chat_id = ?
            ORDER BY sequence_number
            """,
            (chat_id,),
        ).fetchall()

    return [
        StoredMessage(
            message_id=row["message_id"],
            session_id=row["session_id"],
            sequence_number=row["sequence_number"],
            created_at=row["created_at"],
            message=_row_to_message(row),
        )
        for row in rows
    ]