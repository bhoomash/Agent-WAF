import json
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.execute import run_waf_pipeline
from app.auth.dependencies import get_current_agent
from app.database.models.enums import ActionType
from app.database.models.user import Agent
from app.database.session import get_db
from app.schemas.chat import AgentChatRequest, AgentChatResponse, AgentChatToolCall
from app.schemas.execution import ExecuteRequest
from app.services.llm.openai_agent import get_openai_agent_client

router = APIRouter()

TOOL_ACTION_DEFAULTS: dict[str, ActionType] = {
    "read_database": ActionType.READ,
    "search": ActionType.READ,
    "email": ActionType.CREATE,
    "crm": ActionType.UPDATE,
    "slack": ActionType.EXECUTE,
    "github": ActionType.EXECUTE,
}

SYSTEM_PROMPT = (
    "You are an enterprise AI agent. Every tool call you request is inspected and may be "
    "allowed, blocked, or held for human confirmation by the Agent WAF security gateway "
    "before it executes. Explain results to the user plainly."
)


@router.post("/agent/chat", response_model=AgentChatResponse)
async def agent_chat(
    payload: AgentChatRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
) -> AgentChatResponse:
    client = get_openai_agent_client()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": payload.message},
    ]

    first_turn = await client.chat(messages)
    tool_call_results: list[AgentChatToolCall] = []

    if first_turn["tool_calls"]:
        assistant_msg = {
            "role": "assistant",
            "content": first_turn["content"] or "",
            "tool_calls": [
                {
                    "id": tc["id"],
                    "type": "function",
                    "function": {"name": tc["name"], "arguments": tc["arguments"]},
                }
                for tc in first_turn["tool_calls"]
            ],
        }
        messages.append(assistant_msg)

        for tc in first_turn["tool_calls"]:
            try:
                arguments = json.loads(tc["arguments"]) if tc["arguments"] else {}
            except json.JSONDecodeError:
                arguments = {}

            action_type = TOOL_ACTION_DEFAULTS.get(tc["name"], ActionType.EXECUTE)
            exec_request = ExecuteRequest(
                agent_id=agent.id,
                session_id=uuid.UUID(payload.session_id) if payload.session_id else None,
                tool=tc["name"],
                action_type=action_type,
                parameters=arguments,
            )
            execution = await run_waf_pipeline(exec_request, request, db, agent)
            tool_call_results.append(
                AgentChatToolCall(tool=tc["name"], arguments=arguments, execution=execution)
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(
                        {
                            "decision": execution.decision,
                            "status": execution.status,
                            "result": execution.result,
                            "message": execution.message,
                        }
                    ),
                }
            )

        final_turn = await client.chat(messages)
        reply = final_turn["content"]
    else:
        reply = first_turn["content"]

    return AgentChatResponse(reply=reply, tool_calls=tool_call_results)
