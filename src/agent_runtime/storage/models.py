from datetime import datetime

from pydantic import BaseModel

from agent_runtime.llm.models import Message


class StoredMessage(BaseModel):
    message_id: str
    session_id: str
    sequence_number: int
    created_at: datetime
    message: Message