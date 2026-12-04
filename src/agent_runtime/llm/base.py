# regardless of whether we are using openai or anthropic, our runtime needs a common way to communicate with an LLM.

from abc import ABC, abstractmethod
from agent_runtime.llm.models import LLMResponse, Message

class BaseLLM(ABC):
    @abstractmethod
    async def generate(
        self,
        messages: list[Message],
        tools: list[dict] | None = None,
    ) -> LLMResponse:
        """Generate a response from LLM."""

# Here's the lifecycle:
# 1. Runtime calls generate()
   
# Passes conversation history and available tools.
# 2. Messages are converted
   
# _convert_message() translates our messages into OpenAI's format.
# 3. OpenAI API is called
   
# The asynchronous request is sent.
# 4. Response is processed
   
# We extract text, tool calls, finish reason and token usage.
# 5. Internal response is returned
   
# The runtime receives an LLMResponse, independent of OpenAI's raw response structure.