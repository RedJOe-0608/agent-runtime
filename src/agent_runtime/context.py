from abc import ABC, abstractmethod

from agent_runtime.llm.models import Message
from agent_runtime.storage.messages import get_session_messages

DEFAULT_SYSTEM_PROMPT = (
    "You are a helpful personal assistant. "
    "Use the available tools when they help you answer."
)

class ContextBuilder(ABC):
    @abstractmethod
    def build(self, chat_id: str, session_id: str) -> list[Message]:
        """
            Return the messages to send to the llm at the start of a run.
        """

class SessionContextBuilder(ContextBuilder):
    """
    System prompt + this session's saved messages. Replaced by the layered builder.
    """
    def __init__(self, system_prompt: str = DEFAULT_SYSTEM_PROMPT):
        self.system_prompt = system_prompt

    def build(self, chat_id: str, session_id: str) -> list[Message]:
        return [
            Message(role="system", content=self.system_prompt),
            *get_session_messages(session_id)
        ]