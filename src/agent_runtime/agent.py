
from agent_runtime.llm.base import BaseLLM
from agent_runtime.tools.registry import ToolRegistry
from agent_runtime.llm.models import Message, LLMResponse
from agent_runtime.traces.models import AgentTrace, TraceEvent
from agent_runtime.storage.messages import save_message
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
        max_iterations: int = 1
    ):
        self.llm = llm
        self.tools = tools
        self.max_iterations = max_iterations

    async def run(
            self,
            chat_id: str,
            session_id: str, 
            messages: list[Message]) -> AgentRunResult:

        trace = AgentTrace(
            run_id=str(uuid4())
        )

        # First LLM call
        llm_call_event = TraceEvent(
            event_type="llm_call",
            input={
                "messages": [
                    message.model_dump()
                    for message in messages
                ],
                "tools": self.tools.get_definitions()
            }
        )

        trace.events.append(llm_call_event)

        start = time.perf_counter()

        response = await self.llm.generate(
            messages=messages,
            tools=self.tools.get_definitions()
        )

        llm_call_event.duration_ms = (
            time.perf_counter() - start
        ) * 1000

        trace.events.append(
            TraceEvent(
                event_type="llm_response",
                output=response.model_dump()
            )
        )

        for _ in range(self.max_iterations):

            if not response.tool_calls:
                assistant_message = Message(
                    role="assistant",
                    content=response.content,
                )

                messages.append(assistant_message)
                save_message(chat_id, session_id, assistant_message)

                return AgentRunResult(
                    response=response,
                    trace=trace
                )

            assistant_message = Message(
                    role="assistant",
                    tool_calls=response.tool_calls,
            )

            messages.append(assistant_message)

            save_message(chat_id, session_id, assistant_message)
            

            for tool_call in response.tool_calls:

                trace.events.append(
                    TraceEvent(
                        event_type="tool_call",
                        correlation_id=tool_call.id,
                        input={
                            "name": tool_call.name,
                            "arguments": tool_call.arguments
                        }
                    )
                )

                tool_start = time.perf_counter()

                try:
                    result = self.tools.execute(tool_call)

                except Exception as e:
                    tool_duration_ms = (
                        time.perf_counter() - tool_start
                    ) * 1000

                    trace.events.append(
                        TraceEvent(
                            event_type="tool_error",
                            correlation_id=tool_call.id,
                            duration_ms=tool_duration_ms,
                            error=str(e)
                        )
                    )
                    raise

                tool_duration_ms = (
                    time.perf_counter() - tool_start
                ) * 1000

                trace.events.append(
                    TraceEvent(
                        event_type="tool_result",
                        correlation_id=tool_call.id,
                        output={
                            "result": str(result)
                        },
                        duration_ms=tool_duration_ms
                    )
                )

                
                tool_message = Message(
                        role="tool",
                        content=str(result),
                        tool_call_id=tool_call.id,
                )

                messages.append(tool_message)

                save_message(chat_id, session_id, tool_message)
                

            # Subsequent LLM call
            llm_call_event = TraceEvent(
                event_type="llm_call",
                input={
                    "messages": [
                        message.model_dump()
                        for message in messages
                    ],
                    "tools": self.tools.get_definitions()
                }
            )

            trace.events.append(llm_call_event)

            start = time.perf_counter()

            response = await self.llm.generate(
                messages=messages,
                tools=self.tools.get_definitions()
            )

            llm_call_event.duration_ms = (
                time.perf_counter() - start
            ) * 1000

            trace.events.append(
                TraceEvent(
                    event_type="llm_response",
                    output=response.model_dump()
                )
            )

        if not response.tool_calls:
            assistant_message = Message(
                role="assistant",
                content=response.content,
            )

            messages.append(assistant_message)
            save_message(chat_id, session_id, assistant_message)

            return AgentRunResult(
                response=response,
                trace=trace
            )

        error_message = (
            f"Agent exceeded maximum iterations ({self.max_iterations})"
        )

        trace.events.append(
            TraceEvent(
                event_type="agent_error",
                error=error_message
            )
        )

        raise AgentExecutionError(
            message=error_message,
            trace=trace
        )
