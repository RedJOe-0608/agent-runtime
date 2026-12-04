from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


TraceEventType = Literal[
    "llm_call",
    "llm_response",
    "tool_call",
    "tool_result",
    "tool_error",
    "agent_error",
]

class TraceEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid4()))         # uniquely identifies each event
    event_type: TraceEventType                                          
    correlation_id: str | None = None                                   # connects related events
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    input: dict[str, Any] = Field(default_factory=dict)
    output: dict[str, Any] = Field(default_factory=dict)

    duration_ms: float | None = None
    error: str | None = None

class AgentTrace(BaseModel):
    run_id: str
    events: list[TraceEvent] = Field(default_factory=list)