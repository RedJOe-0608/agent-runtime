from agent_runtime.llm.base import BaseLLM
from agent_runtime.tools.registry import ToolRegistry
from agent_runtime.llm.models import Message, LLMResponse

class Agent:
    def __init__(
        self,
        llm: BaseLLM,           # the agent needs a model to reason and decide what to do
        tools: ToolRegistry,     # the agent needs access to capabilities it can execute
        max_iterations: int = 10
    ):
        self.llm = llm
        self.tools = tools
        self.max_iterations = max_iterations

    async def run(self, messages: list[Message]) -> LLMResponse:
        response = await self.llm.generate(
            messages=messages,
            tools=self.tools.get_definitions()
        )

        # the loop has two possible termination paths:
        # 1. when the llm does not request any more tools
        # 2. maximum iterations reached: raises an error
        for _ in range(self.max_iterations):

            if not response.tool_calls:
                return response

            messages.append(
                Message(
                    role="assistant",
                    tool_calls=response.tool_calls,
                )
            ) 

            for tool_call in response.tool_calls:
                result = self.tools.execute(tool_call)

                messages.append(
                    Message(
                        role="tool",
                        content=str(result),
                        tool_call_id=tool_call.id,
                    )
                )

            response = await self.llm.generate(
                messages=messages,
                tools=self.tools.get_definitions()
            )

        if not response.tool_calls:
            return response

        raise RuntimeError(
            f"Agent exceeded maximum iterations ({self.max_iterations})"
        )