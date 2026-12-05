import json
from datetime import datetime, timezone
from uuid import uuid4

from .database import get_connection
from agent_runtime.llm.models import Message

def save_message(session_id: str, message: Message):
    now = datetime.now(timezone.utc).isoformat()
    message_id = str(uuid4())

    tool_calls = json.dumps(
        [
            tool_call.model_dump()
            for tool_call in message.tool_calls
        ]
    )

    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO messages (
                message_id,
                session_id,
                sequence_number,
                role,
                content,
                tool_calls,
                tool_call_id,
                created_at
            )
            VALUES (
                ?, ?,
                (
                    SELECT COALESCE(MAX(sequence_number), 0) + 1
                    FROM messages
                    WHERE session_id = ?
                ),
                ?, ?, ?, ?, ?
            )
            """,
            (
                message_id,
                session_id,
                session_id,
                message.role,
                message.content,
                tool_calls,
                message.tool_call_id,
                now,
            )
        )

    return message_id

def get_messages(session_id: str) -> list[Message]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM messages
            WHERE session_id = ?
            ORDER BY sequence_number
            """,
            (session_id,)
        ).fetchall()

    messages = []

    for row in rows:
        message = Message(
            role=row["role"],
            content=row["content"],
            tool_calls=json.loads(row["tool_calls"]),
            tool_call_id=row["tool_call_id"],
        )

        messages.append(message)

    return messages