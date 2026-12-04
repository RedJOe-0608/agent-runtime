from agent_runtime.tools.models import ToolDefinition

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

    def execute(self, tool_call):
        tool = self.tools.get(tool_call.name)

        if tool is None:
            raise ValueError(f"Unknown tool: {tool_call.name}")

        return tool.function(**tool_call.arguments)