
from agent_runtime.llm.base import BaseLLM
from agent_runtime.tools.registry import ToolRegistry
from agent_runtime.llm.models import Message, LLMResponse, ToolCall
from agent_runtime.traces.models import AgentTrace, TraceEvent
from agent_runtime.storage.messages import save_message
from agent_runtime.context import ContextBuilder, SessionContextBuilder
from pydantic import BaseModel
from uuid import uuid4
import time


class AgentRunResult(BaseModel):
    response: LLMResponse
    trace: AgentTrace


class AgentExecutionError(Exception):
    def __init__(self, message: str, trace: AgentTrace):
        super().__init__(message)
        self.trace = trace


class Agent:
    def __init__(
        self,
        llm: BaseLLM,               # the agent needs a model to reason and decide what to do
        tools: ToolRegistry,        # the agent needs access to capabilities it can execute
        context_builder: ContextBuilder | None = None,
        max_iterations: int = 10
    ):
        self.llm = llm
        self.tools = tools
        self.context_builder = context_builder or SessionContextBuilder()
        self.max_iterations = max_iterations

    async def _call_llm(
        self,
        messages: list[Message],
        trace: AgentTrace      
    ) -> LLMResponse:
        tools = self.tools.get_definitions()

        llm_call_event = TraceEvent(
            event_type="llm_call",
            input={
                "messages": [message.model_dump() for message in messages],
                "tools": tools,
            }
        )
        trace.events.append(llm_call_event)

        start = time.perf_counter()
        response = await self.llm.generate(messages, tools)

        llm_call_event.duration_ms = (time.perf_counter() - start) * 1000

        trace.events.append(
            TraceEvent(event_type="llm_response", output=response.model_dump()),
        )

        return response

    async def _run_tool(self, tool_call: ToolCall, trace: AgentTrace) -> Message:
        trace.events.append(
            TraceEvent(
                event_type="tool_call",
                correlation_id=tool_call.id,
                input={"name": tool_call.name, "arguments": tool_call.arguments},
            )
        )

        start = time.perf_counter()
        try:
            result = await self.tools.execute(tool_call)
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            trace.events.append(
                TraceEvent(
                    event_type="tool_error",
                    correlation_id=tool_call.id,
                    duration_ms=(time.perf_counter() - start) * 1000,
                    error=error,
                )
            )
            return Message(
                role="tool",
                content=f"Error: {error}",
                tool_call_id=tool_call.id
            )

        trace.events.append(
            TraceEvent(
                event_type="tool_result",
                correlation_id=tool_call.id,
                output={"result": str(result)},
                duration_ms=(time.perf_counter() - start) * 1000,
            )
        )
        return Message(role="tool", content=str(result), tool_call_id=tool_call.id)

    async def run(
        self,
        chat_id: str,
        session_id: str,
    ) -> AgentRunResult:
        trace = AgentTrace(run_id=str(uuid4()))

        messages = self.context_builder.build(chat_id, session_id)

        for _ in range(self.max_iterations):
            response = await self._call_llm(messages, trace)

            assistant_message = Message(
                role="assistant",
                content=response.content,
                tool_calls=response.tool_calls,
            )
            messages.append(assistant_message)
            save_message(chat_id, session_id, assistant_message)

            # No tool calls means the model has given its final answer.
            if not response.tool_calls:
                return AgentRunResult(response=response, trace=trace)

            for tool_call in response.tool_calls:
                tool_message = await self._run_tool(tool_call, trace)
                messages.append(tool_message)
                save_message(chat_id, session_id, tool_message)

        error_message = (
            f"Agent exceeded maximum iterations ({self.max_iterations})"
        )
        trace.events.append(
            TraceEvent(event_type="agent_error", error=error_message)
        )
        raise AgentExecutionError(message=error_message, trace=trace)