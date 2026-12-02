# regardless of whether we are using openai or anthropic, our runtime needs a common way to communicate with an LLM.

from abc import ABC, abstractmethod
from agent_runtime.llm.models import LLMResponse, Message

class BaseLLM(ABC):
    @abstractmethod
    async def generate(
        self,
        messages: list[Message],
    ) -> LLMResponse:
        """Generate a response from LLM."""
