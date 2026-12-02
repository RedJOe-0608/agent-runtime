import os
from agent_runtime.llm.base import BaseLLM
from agent_runtime.llm.models import LLMResponse, Message, ToolCall
from openai import AsyncOpenAI
from typing import Any
import json

class OpenAIProvider(BaseLLM):

    def __init__(self, model="gpt-4.1-mini"):
        self.client = AsyncOpenAI(
            api_key=os.getenv("OPENAI_API_KEY")
        )
        self.model = model

    def _convert_message(self, message: Message) -> dict[str, Any]:
        result = {"role": message.role}

        if message.content is not None:
            result["content"] = message.content

        if message.tool_call_id is not None:
            result["tool_call_id"] = message.tool_call_id

        if message.tool_calls:
            result["tool_calls"] = [
                {
                    "id": tool_call.id,
                    "type": "function",
                    "function": {
                        "name": tool_call.name,
                        "arguments": json.dumps(tool_call.arguments),
                    },
                }
                for tool_call in message.tool_calls
            ]

        return result

    async def generate(
            self,
            messages: list[Message],
            tools: list[dict] | None = None,
    ) -> LLMResponse:

        openai_messages = [
             self._convert_message(message)
            for message in messages
        ]

        response = await self.client.chat.completions.create(
            model=self.model,
            messages=openai_messages,
            tools=tools
        )

        choice = response.choices[0]
        message = choice.message

        tool_calls: list[ToolCall] = []

        if message.tool_calls:
            for tool_call in message.tool_calls:
                tool_calls.append(
                    ToolCall(
                        id=tool_call.id,
                        name=tool_call.function.name,
                        arguments=json.loads(tool_call.function.arguments),
                    )
                )

        finish_reason = choice.finish_reason
        usage = response.usage

        if finish_reason in ("content_filter", "function_call"):
            finish_reason = "error"

        return LLMResponse(
            content=message.content,
            tool_calls=tool_calls,
            finish_reason=finish_reason,
            usage={
                'prompt_tokens': usage.prompt_tokens if usage else 0,
                "completion_tokens": usage.completion_tokens if usage else 0,
                "total_tokens": usage.total_tokens if usage else 0
            },
        )

