import os
from agent_runtime.llm.base import BaseLLM
from agent_runtime.llm.models import LLMResponse, Message, ToolCall
from openai import AsyncOpenAI
from typing import Any
import json

# connection between our agent runtime and OpenAI's API. The idea is, our agent runtime does not need to know about OpenAI's specific message format.
class OpenAIProvider(BaseLLM):

    def __init__(self, model="gpt-4.1-mini"):
        self.client = AsyncOpenAI(
            api_key=os.getenv("OPENAI_API_KEY")
        )
        self.model = model

    #converts our internal messages into OpenAI API requests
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

    def _convert_tools(self, tools: list[dict] | None):
        if not tools:
            return None

        return [
             {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["parameters"],
            },
        }
        for tool in tools
        ]

    async def generate(
            self,
            messages: list[Message],
            tools: list[dict] | None = None,
    ) -> LLMResponse:

        # convert every internal Message into an OpenAI-compatible dictionary.
        openai_messages = [
             self._convert_message(message)
            for message in messages
        ]

        #convert tools into OpenAI-compatible format
        openai_tools = self._convert_tools(tools)

        response = await self.client.chat.completions.create(
            model=self.model,
            messages=openai_messages,
            tools=openai_tools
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

