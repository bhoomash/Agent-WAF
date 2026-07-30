from openai import AsyncOpenAI

from app.config.settings import get_settings

TOOL_FUNCTION_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "read_database",
            "description": "Read rows from a database table, optionally filtered.",
            "parameters": {
                "type": "object",
                "properties": {
                    "table": {"type": "string"},
                    "filters": {"type": "object"},
                    "limit": {"type": "integer"},
                },
                "required": ["table"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search",
            "description": "Search for information relevant to the user's request.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "email",
            "description": "Send an email.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["to", "subject", "body"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "crm",
            "description": "Read or update a CRM contact record.",
            "parameters": {
                "type": "object",
                "properties": {
                    "contact_id": {"type": "string"},
                    "data": {"type": "object"},
                },
                "required": ["contact_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "slack",
            "description": "Post a message to a Slack channel.",
            "parameters": {
                "type": "object",
                "properties": {
                    "channel": {"type": "string"},
                    "text": {"type": "string"},
                },
                "required": ["channel", "text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "github",
            "description": "Read repo info or create/list issues on GitHub.",
            "parameters": {
                "type": "object",
                "properties": {
                    "repo": {"type": "string"},
                    "operation": {"type": "string"},
                    "data": {"type": "object"},
                },
                "required": ["repo", "operation"],
            },
        },
    },
]


class GroqAgentClient:
    """Groq exposes an OpenAI-compatible chat-completions API (including tool/function
    calling), so the official `openai` SDK is reused here pointed at Groq's base URL."""

    def __init__(self) -> None:
        settings = get_settings()
        self._model = settings.GROQ_MODEL
        self._client = AsyncOpenAI(api_key=settings.GROQ_API_KEY, base_url=settings.GROQ_BASE_URL)

    async def chat(self, messages: list[dict]) -> dict:
        response = await self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            tools=TOOL_FUNCTION_SCHEMAS,
            tool_choice="auto",
        )
        choice = response.choices[0].message
        return {
            "content": choice.content,
            "tool_calls": [
                {
                    "id": tc.id,
                    "name": tc.function.name,
                    "arguments": tc.function.arguments,
                }
                for tc in (choice.tool_calls or [])
            ],
        }


def get_groq_agent_client() -> GroqAgentClient:
    return GroqAgentClient()
