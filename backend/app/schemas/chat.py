from pydantic import BaseModel

from app.schemas.execution import ExecuteResponse


class AgentChatRequest(BaseModel):
    message: str
    session_id: str | None = None


class AgentChatToolCall(BaseModel):
    tool: str
    arguments: dict
    execution: ExecuteResponse


class AgentChatResponse(BaseModel):
    reply: str | None
    tool_calls: list[AgentChatToolCall]
