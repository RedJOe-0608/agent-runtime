from agent_runtime.tools.models import ToolDefinition
import asyncio
import inspect

class ToolRegistry:
    def __init__(self):
        self.tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition):
        self.tools[tool.name] = tool

    # this is the llm facing tool definitions
    def get_definitions(self) -> list[dict]:
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters
            }
            for tool in self.tools.values()
        ]

    async def execute(self, tool_call):
        tool = self.tools.get(tool_call.name)

        if tool is None:
            raise ValueError(f"Unknown tool: {tool_call.name}")

        if inspect.iscoroutinefunction(tool.function):
            return await tool.function(**tool_call.arguments)

        # Plain (non-async) functions run in a helper thread so they can't block the event loop.
        return await asyncio.to_thread(tool.function, **tool_call.arguments)