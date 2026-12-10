"""The agentic tool-calling loop: model -> tools -> model, under policy.

Decoupled from the router on purpose. It takes a ``ModelFn`` (anything that maps
messages + tools to an OpenAI chat response), the registry, the policy, and an
optional approval callback. The presence of that callback is exactly what makes
the session *interactive*: with it, an ``ask`` verdict becomes a human prompt;
without it, ``ask`` degrades to ``deny`` (see :mod:`tico_llm.tools.policy`).
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from pydantic import BaseModel, Field

from tico_llm.tools.base import ToolSpec
from tico_llm.tools.policy import AuditLogger, PolicyDecision, ToolPolicy
from tico_llm.tools.registry import ToolRegistry

#: Maps messages + tools to a raw OpenAI chat-completion response dict.
ModelFn = Callable[[list[dict[str, Any]], list[dict[str, Any]]], Awaitable[dict[str, Any]]]
#: Asks a human to approve one call; returns True to allow.
ApprovalFn = Callable[[ToolSpec, dict[str, Any], PolicyDecision], Awaitable[bool]]

_MAX_TOOL_RESULT_CHARS = 8000


class ToolStep(BaseModel):
    """A transparency record of one tool call (no argument values kept)."""

    tool: str
    arguments_keys: list[str] = Field(default_factory=list)
    access: str
    permission: str
    executed: bool
    reason: str
    is_error: bool = False
    content_preview: str = ""


class ToolLoopResult(BaseModel):
    response: dict[str, Any]
    steps: list[ToolStep] = Field(default_factory=list)
    iterations: int = 0
    stopped_on_limit: bool = False


def _message_of(response: dict[str, Any]) -> dict[str, Any]:
    choices = response.get("choices") or []
    if not choices:
        return {}
    return choices[0].get("message") or {}


_DECODER = json.JSONDecoder()
#: Cap on recovered calls, so a model that lists a dozen does not flood a round.
_MAX_TEXT_CALLS = 4


def _as_call(data: Any, registry: ToolRegistry) -> dict[str, Any] | None:
    """Read one decoded object as a tool call, if it names a registered tool."""
    if not isinstance(data, dict):
        return None
    name = data.get("name") or (data.get("function") or {}).get("name")
    if not isinstance(name, str) or registry.resolve(name) is None:
        return None
    arguments = data.get("arguments")
    if arguments is None:
        arguments = data.get("parameters")
    if arguments is None:
        arguments = (data.get("function") or {}).get("arguments")
    if isinstance(arguments, str):
        # Some models nest the arguments as a JSON string, as the wire format does.
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            return None
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return None
    return {"name": name, "arguments": arguments}


def _text_tool_calls(
    message: dict[str, Any], registry: ToolRegistry
) -> list[dict[str, Any]] | None:
    """Recover tool calls a model wrote as text instead of as ``tool_calls``.

    Small local models often know which tool they want but write it as JSON in
    the reply - bare, fenced, or narrated in prose ("Question 1: ... {json}").
    Every ``{`` in the text is offered to the JSON decoder, which both finds
    those objects wherever they sit and shrugs off malformed wrapping such as a
    doubled brace, since decoding simply starts at the inner one.

    Naming a *registered* tool is the guard against reading an ordinary answer
    as a call, and the recovered calls still go through the policy like any
    other. Returns ``None`` when the message holds no such object.
    """
    content = message.get("content")
    if not isinstance(content, str):
        return None

    calls: list[dict[str, Any]] = []
    seen: set[str] = set()
    index = content.find("{")
    while index != -1 and len(calls) < _MAX_TEXT_CALLS:
        try:
            data, end = _DECODER.raw_decode(content, index)
        except ValueError:
            index = content.find("{", index + 1)
            continue
        call = _as_call(data, registry)
        if call is not None:
            key = f"{call['name']}:{json.dumps(call['arguments'], sort_keys=True)}"
            if key not in seen:
                seen.add(key)
                calls.append(call)
            index = content.find("{", end)
        else:
            # Not a call: look inside it, a call may be nested further in.
            index = content.find("{", index + 1)

    if not calls:
        return None
    return [
        {
            "id": f"call_text_{i}",
            "type": "function",
            "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])},
        }
        for i, c in enumerate(calls)
    ]


_ANSWER_NUDGE = (
    "Answer the user's question now, using the tool results above. "
    "Reply in the user's language and do not call any more tools."
)

#: Steers the model to *answer* from a tool result instead of echoing it. Small
#: models tend to paste the raw tool output back -- template tags and all -- when
#: a prompt like "read file X" leaves them no task beyond reading.
_TOOL_SYSTEM_GUIDANCE = (
    "You can call tools to gather information. After a tool returns, read its "
    "result and answer the user's request in your own words and in the user's "
    "language. Do not paste the raw tool output back verbatim, and never include "
    "tool or template markup such as <tool_response> tags in your reply."
)


def _with_tool_guidance(convo: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prepend, or merge into, a system message steering tool-result answers.

    A leading system message already in the conversation is augmented (not
    duplicated), since many chat templates honour only the first one.
    """
    if convo and convo[0].get("role") == "system":
        head = dict(convo[0])
        existing = head.get("content")
        if isinstance(existing, str) and existing.strip():
            head["content"] = f"{existing}\n\n{_TOOL_SYSTEM_GUIDANCE}"
        else:
            head["content"] = _TOOL_SYSTEM_GUIDANCE
        return [head, *convo[1:]]
    return [{"role": "system", "content": _TOOL_SYSTEM_GUIDANCE}, *convo]


def _is_blank(response: dict[str, Any]) -> bool:
    message = _message_of(response)
    content = message.get("content")
    return not message.get("tool_calls") and not (
        isinstance(content, str) and content.strip()
    )


def _truncate(text: str) -> str:
    if len(text) <= _MAX_TOOL_RESULT_CHARS:
        return text
    return text[:_MAX_TOOL_RESULT_CHARS] + "\n...[truncated]"


class ToolLoop:
    """Runs model<->tool rounds until the model answers or the budget is spent."""

    def __init__(
        self,
        registry: ToolRegistry,
        policy: ToolPolicy,
        audit: AuditLogger | None = None,
        approval: ApprovalFn | None = None,
        max_iterations: int = 6,
    ) -> None:
        self.registry = registry
        self.policy = policy
        self.audit = audit
        self.approval = approval
        self.max_iterations = max(1, max_iterations)

    @property
    def interactive(self) -> bool:
        return self.approval is not None

    async def _handle_call(self, call: dict[str, Any]) -> tuple[dict[str, Any], ToolStep]:
        """Gate and execute one tool call; return its tool-message and step."""
        call_id = call.get("id") or ""
        fn = call.get("function") or {}
        name = fn.get("name") or ""
        raw_args = fn.get("arguments") or "{}"

        def _tool_msg(content: str) -> dict[str, Any]:
            return {"role": "tool", "tool_call_id": call_id, "content": content}

        try:
            arguments = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            if not isinstance(arguments, dict):
                raise ValueError("arguments must be an object")
        except (json.JSONDecodeError, ValueError, TypeError):
            step = ToolStep(
                tool=name, access="unknown", permission="deny", executed=False,
                reason="invalid tool arguments (not a JSON object)", is_error=True,
            )
            return _tool_msg("Error: tool arguments were not valid JSON."), step

        found = self.registry.resolve(name)
        if found is None:
            step = ToolStep(
                tool=name, arguments_keys=sorted(arguments.keys()), access="unknown",
                permission="deny", executed=False, reason="unknown tool", is_error=True,
            )
            return _tool_msg(f"Error: unknown tool {name!r}."), step

        _provider, spec = found
        decision = self.policy.decide(spec, arguments, interactive=self.interactive)

        permission = decision.permission
        if permission == "ask" and self.approval is not None:
            approved = await self.approval(spec, arguments, decision)
            permission = "allow" if approved else "deny"

        if permission != "allow":
            if self.audit is not None:
                self.audit.record(spec, decision, executed=False, arguments=arguments)
            content = f"Denied by policy: {decision.reason}"
            step = ToolStep(
                tool=spec.name, arguments_keys=sorted(arguments.keys()), access=decision.access,
                permission="deny", executed=False, reason=decision.reason, is_error=True,
                content_preview=content,
            )
            return _tool_msg(content), step

        result = await self.registry.call(spec.name, arguments)
        if self.audit is not None:
            self.audit.record(spec, decision, executed=True, arguments=arguments)
        content = _truncate(result.content)
        step = ToolStep(
            tool=spec.name, arguments_keys=sorted(arguments.keys()), access=decision.access,
            permission="allow", executed=True, reason=decision.reason,
            is_error=result.is_error, content_preview=content[:200],
        )
        return _tool_msg(content), step

    async def run_events(
        self,
        messages: list[dict[str, Any]],
        model_fn: ModelFn,
    ) -> AsyncIterator[dict[str, Any]]:
        """Drive the loop, yielding ``step`` events then one ``final`` event.

        Each ``{"type": "step", "step": ToolStep}`` is emitted as the call
        happens, so a streaming caller can show tool activity live. The closing
        ``{"type": "final", "response", "iterations", "stopped_on_limit"}`` carries
        the model's answer.
        """
        tools = self.registry.openai_tools()
        convo = [dict(m) for m in messages]
        if tools:
            convo = _with_tool_guidance(convo)
        ran_tools = False

        for i in range(self.max_iterations):
            response = await model_fn(convo, tools)
            message = _message_of(response)
            tool_calls = message.get("tool_calls")
            if not tool_calls:
                recovered = _text_tool_calls(message, self.registry)
                if recovered:
                    tool_calls = recovered
                    # Keep the transcript consistent: the assistant turn is a
                    # tool call, not the JSON text it was written as.
                    message = {"role": "assistant", "content": None, "tool_calls": recovered}
            if not tool_calls:
                # Some models go silent after several tool rounds. Having run
                # tools and then showing nothing is the worst outcome, so ask
                # once more, without tools, for the answer.
                if ran_tools and _is_blank(response):
                    response = await model_fn(
                        [*convo, {"role": "user", "content": _ANSWER_NUDGE}], []
                    )
                yield {
                    "type": "final",
                    "response": response,
                    "iterations": i + 1,
                    "stopped_on_limit": False,
                }
                return

            convo.append(message)
            for call in tool_calls:
                tool_msg, step = await self._handle_call(call)
                convo.append(tool_msg)
                ran_tools = True
                yield {"type": "step", "step": step}

        # Budget spent with tools still pending: force a text-only final answer.
        response = await model_fn(convo, [])
        if _is_blank(response):
            response = await model_fn(
                [*convo, {"role": "user", "content": _ANSWER_NUDGE}], []
            )
        yield {
            "type": "final",
            "response": response,
            "iterations": self.max_iterations,
            "stopped_on_limit": True,
        }

    async def run(
        self,
        messages: list[dict[str, Any]],
        model_fn: ModelFn,
    ) -> ToolLoopResult:
        steps: list[ToolStep] = []
        final: dict[str, Any] = {}
        async for event in self.run_events(messages, model_fn):
            if event["type"] == "step":
                steps.append(event["step"])
            else:
                final = event
        return ToolLoopResult(
            response=final.get("response", {}),
            steps=steps,
            iterations=final.get("iterations", 0),
            stopped_on_limit=final.get("stopped_on_limit", False),
        )
