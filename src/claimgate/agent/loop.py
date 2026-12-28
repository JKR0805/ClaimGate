"""A plain tool-calling loop. One agent, a step limit, no framework."""

import json
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal, NamedTuple, Protocol

MAX_STEPS = 8
FINAL_TOOL = "propose_decision"

Ending = Literal["proposed", "limit", "no_tool_call", "unknown_tool", "tool_error", "model_error"]


class ToolCall(NamedTuple):
    id: str
    name: str
    arguments: str


class Turn(NamedTuple):
    content: str
    calls: list[ToolCall]
    input_tokens: int = 0
    output_tokens: int = 0


class AgentModel(Protocol):
    def complete(
        self, messages: Sequence[dict[str, Any]], tools: Sequence[dict[str, Any]]
    ) -> Turn: ...


class Tool(NamedTuple):
    name: str
    description: str
    parameters: dict[str, Any]  # JSON schema properties; every one is required
    run: Callable[..., Any]

    def schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": self.parameters,
                    "required": list(self.parameters),
                },
            },
        }


class AgentResult(NamedTuple):
    ending: Ending
    proposal: dict[str, Any] | None
    messages: list[dict[str, Any]]
    input_tokens: int
    output_tokens: int
    error: str | None = None

    @property
    def needs_review(self) -> bool:
        """Everything except a proposal goes to a person."""
        return self.ending != "proposed"


class LiteLLMModel:
    def __init__(self, model: str, timeout: float = 90.0, max_tokens: int = 4096) -> None:
        from claimgate import settings

        settings.load_env()
        self.model, self.timeout, self.max_tokens = model, timeout, max_tokens

    def complete(
        self, messages: Sequence[dict[str, Any]], tools: Sequence[dict[str, Any]]
    ) -> Turn:
        import litellm

        response = litellm.completion(
            model=self.model, messages=list(messages), tools=list(tools), temperature=0,
            max_tokens=self.max_tokens, timeout=self.timeout, num_retries=2,
        )
        message = response.choices[0].message
        calls = [
            ToolCall(c.id, c.function.name, c.function.arguments or "{}")
            for c in message.tool_calls or []
        ]
        usage = response.usage
        return Turn(message.content or "", calls, usage.prompt_tokens, usage.completion_tokens)


def run_agent(
    model: AgentModel, tools: Sequence[Tool], system: str, task: str, max_steps: int = MAX_STEPS
) -> AgentResult:
    by_name: Mapping[str, Tool] = {t.name: t for t in tools}
    schemas = [t.schema() for t in tools]
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system}, {"role": "user", "content": task}
    ]
    used = made = 0

    def end(
        ending: Ending, proposal: dict[str, Any] | None = None, error: str | None = None
    ) -> AgentResult:
        return AgentResult(ending, proposal, messages, used, made, error)

    for _ in range(max_steps):
        try:
            turn = model.complete(messages, schemas)
        except Exception as error:  # noqa: BLE001 - any model failure means review
            return end("model_error", error=type(error).__name__)
        used, made = used + turn.input_tokens, made + turn.output_tokens
        message: dict[str, Any] = {"role": "assistant", "content": turn.content}
        if turn.calls:
            message["tool_calls"] = [
                {"id": c.id, "type": "function",
                 "function": {"name": c.name, "arguments": c.arguments}}
                for c in turn.calls
            ]
        messages.append(message)
        if not turn.calls:
            return end("no_tool_call")
        for call in turn.calls:
            tool = by_name.get(call.name)
            if tool is None:
                return end("unknown_tool", error=call.name)
            try:
                arguments = json.loads(call.arguments or "{}")
                result = tool.run(**arguments)
            except Exception as error:  # noqa: BLE001 - any tool failure means review
                return end("tool_error", error=f"{call.name}: {type(error).__name__}")
            messages.append({
                "role": "tool", "tool_call_id": call.id, "name": call.name,
                "content": json.dumps(result, ensure_ascii=False),
            })
            if call.name == FINAL_TOOL:
                return end("proposed", proposal=arguments)
    return end("limit")
