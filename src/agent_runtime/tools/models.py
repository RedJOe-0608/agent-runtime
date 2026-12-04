from typing import Any, Callable
from pydantic import BaseModel

class ToolDefinition(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]
    function: Callable              # we don't send this to the LLM. this is internal runtime information