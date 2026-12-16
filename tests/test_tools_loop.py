"""Tests for the agentic tool-calling loop under policy."""

from __future__ import annotations

import json
from typing import Any

from tico_llm.tools.base import ToolResult, ToolSpec
from tico_llm.tools.loop import _POST_TOOL_GUIDANCE, ToolLoop
from tico_llm.tools.policy import ToolPolicy
from tico_llm.tools.registry import ToolRegistry


class FakeProvider:
    """Serves a read tool (tico-rag_search) and a write tool (fs-write_file)."""

    name = "fake"

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list_tools(self) -> list[ToolSpec]:
        return [
            ToolSpec(name="tico-rag_search", provider="tico", raw_name="rag_search"),
            ToolSpec(name="fs-write_file", provider="fs", raw_name="write_file"),
        ]

    async def call_tool(self, spec: ToolSpec, arguments: dict[str, Any]) -> ToolResult:
        self.calls.append((spec.name, arguments))
        return ToolResult(content=f"result of {spec.name}")

    async def aclose(self) -> None:
        return None


async def _registry() -> ToolRegistry:
    reg = ToolRegistry([FakeProvider()])
    await reg.load()
    return reg


def _text(text: str) -> dict[str, Any]:
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}


def _call(name: str, args: dict[str, Any], call_id: str = "c1") -> dict[str, Any]:
    return {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args)},
                        }
                    ],
                }
            }
        ]
    }


class ScriptedModel:
    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self.responses = list(responses)
        self.tools_seen: list[list[dict[str, Any]]] = []
        self.convos: list[list[dict[str, Any]]] = []

    async def __call__(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
        self.tools_seen.append(tools)
        self.convos.append([dict(m) for m in messages])
        return self.responses.pop(0)


async def test_direct_answer_without_tools() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy())
    model = ScriptedModel([_text("hello")])
    result = await loop.run([{"role": "user", "content": "hi"}], model)
    assert result.iterations == 1
    assert result.steps == []
    assert result.response["choices"][0]["message"]["content"] == "hello"


async def test_read_tool_then_answer() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy())
    model = ScriptedModel(
        [_call("tico-rag_search", {"query": "x"}), _text("answer with context")]
    )
    result = await loop.run([{"role": "user", "content": "q"}], model)
    assert result.iterations == 2
    assert len(result.steps) == 1
    assert result.steps[0].executed is True
    assert result.steps[0].access == "read"
    # The tool result was fed back as a tool message before the final call.
    final_convo = model.convos[-1]
    assert any(m.get("role") == "tool" for m in final_convo)


async def test_tool_call_written_as_text_is_recovered() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy())
    as_text = '```json\n{"name": "tico-rag_search", "arguments": {"query": "x"}}\n```'
    model = ScriptedModel([_text(as_text), _text("answer with context")])
    result = await loop.run([{"role": "user", "content": "q"}], model)
    assert result.iterations == 2
    assert len(result.steps) == 1
    assert result.steps[0].executed is True
    # The transcript holds a real tool call, not the JSON it was written as.
    assistant = [m for m in model.convos[-1] if m.get("role") == "assistant"][0]
    assert assistant["tool_calls"][0]["function"]["name"] == "tico-rag_search"
    assert assistant["content"] is None


async def test_text_tool_call_still_goes_through_policy() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy())  # headless: a write must be denied
    as_text = json.dumps({"name": "fs-write_file", "arguments": {"path": "x"}})
    model = ScriptedModel([_text(as_text), _text("could not write")])
    result = await loop.run([{"role": "user", "content": "q"}], model)
    assert result.steps[0].executed is False
    assert result.steps[0].permission == "deny"


async def test_json_answer_that_is_not_a_tool_call_is_left_alone() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy())
    for answer in (
        '{"name": "not_a_registered_tool", "arguments": {}}',
        '{"result": 42}',
        "no json here at all",
        '{"name": "tico-rag_search", "arguments": "not json"}',
    ):
        model = ScriptedModel([_text(answer)])
        result = await loop.run([{"role": "user", "content": "q"}], model)
        assert result.steps == []
        assert result.response["choices"][0]["message"]["content"] == answer


async def test_tool_calls_narrated_in_prose_are_recovered() -> None:
    """The shape a small local model actually produced: prose, headings, and
    two calls written inline - one of them wrapped in a doubled brace."""
    provider = FakeProvider()
    reg = ToolRegistry([provider])
    await reg.load()
    loop = ToolLoop(reg, ToolPolicy())
    prose = (
        "Para responder, vou usar o tico-rag_search.\n\n"
        "**Pergunta 1: merge e join?**\n"
        '{{"name": "tico-rag_search", "arguments": {"query": "merge vs join"}}}\n\n'
        "**Pergunta 2: register_buffer?**\n"
        '{"name": "tico-rag_search", "arguments": {"query": "register_buffer"}}'
    )
    model = ScriptedModel([_text(prose), _text("final answer")])
    result = await loop.run([{"role": "user", "content": "q"}], model)
    assert len(result.steps) == 2
    assert all(s.executed for s in result.steps)
    assert [args["query"] for _name, args in provider.calls] == [
        "merge vs join",
        "register_buffer",
    ]
    assert result.response["choices"][0]["message"]["content"] == "final answer"


async def test_repeated_identical_text_calls_run_once() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy())
    same = '{"name": "tico-rag_search", "arguments": {"query": "x"}}'
    model = ScriptedModel([_text(f"first {same} and again {same}"), _text("done")])
    result = await loop.run([{"role": "user", "content": "q"}], model)
    assert len(result.steps) == 1


async def test_blank_answer_after_tools_is_asked_for_again() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy())
    model = ScriptedModel(
        [_call("tico-rag_search", {"query": "x"}), _text("\n"), _text("the real answer")]
    )
    result = await loop.run([{"role": "user", "content": "q"}], model)
    assert result.response["choices"][0]["message"]["content"] == "the real answer"
    # The retry is a text-only call that asks for the answer.
    assert model.tools_seen[-1] == []
    assert model.convos[-1][-1]["role"] == "user"


async def test_blank_answer_without_tools_is_not_retried() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy())
    model = ScriptedModel([_text("")])
    result = await loop.run([{"role": "user", "content": "q"}], model)
    assert len(model.convos) == 1
    assert result.response["choices"][0]["message"]["content"] == ""


async def test_write_denied_headless() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy())  # no approval callback -> headless
    model = ScriptedModel(
        [_call("fs-write_file", {"path": "x", "content": "y"}), _text("ok, I could not write")]
    )
    result = await loop.run([{"role": "user", "content": "write"}], model)
    assert result.steps[0].executed is False
    assert result.steps[0].permission == "deny"
    # The denial was reported back to the model as a tool message.
    tool_msgs = [m for m in model.convos[-1] if m.get("role") == "tool"]
    assert "Denied by policy" in tool_msgs[0]["content"]


async def test_write_allowed_with_approval() -> None:
    reg = await _registry()
    approved_calls: list[str] = []

    async def approve(spec, arguments, decision) -> bool:  # type: ignore[no-untyped-def]
        approved_calls.append(spec.name)
        return True

    loop = ToolLoop(reg, ToolPolicy(), approval=approve)
    model = ScriptedModel(
        [_call("fs-write_file", {"path": "x", "content": "y"}), _text("done")]
    )
    result = await loop.run([{"role": "user", "content": "write"}], model)
    assert result.steps[0].executed is True
    assert approved_calls == ["fs-write_file"]


async def test_approval_rejection_denies() -> None:
    reg = await _registry()

    async def reject(spec, arguments, decision) -> bool:  # type: ignore[no-untyped-def]
        return False

    loop = ToolLoop(reg, ToolPolicy(), approval=reject)
    model = ScriptedModel([_call("fs-write_file", {"path": "x"}), _text("blocked")])
    result = await loop.run([{"role": "user", "content": "write"}], model)
    assert result.steps[0].executed is False


async def test_invalid_arguments_reported() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy())
    bad = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "c1",
                            "type": "function",
                            "function": {"name": "tico-rag_search", "arguments": "{not json"},
                        }
                    ],
                }
            }
        ]
    }
    model = ScriptedModel([bad, _text("recovered")])
    result = await loop.run([{"role": "user", "content": "q"}], model)
    assert result.steps[0].is_error is True
    assert "JSON" in model.convos[-1][-1]["content"]


async def test_tool_guidance_injected_when_tools_present() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy())
    model = ScriptedModel([_text("hi")])
    await loop.run([{"role": "user", "content": "q"}], model)
    systems = [m for m in model.convos[0] if m.get("role") == "system"]
    assert len(systems) == 1
    assert "tools" in systems[0]["content"].lower()
    # The formatting rules now arrive only after a tool has run: naming a
    # failure mode up front is what made the model perform it.
    assert "<tool_response>" not in systems[0]["content"]
    assert "<tool_response>" in _POST_TOOL_GUIDANCE
    assert "find_file" in systems[0]["content"]
    # Same-language instruction is present and explicit.
    assert "user's language" in systems[0]["content"].lower()
    assert "same language" in _POST_TOOL_GUIDANCE.lower()


async def test_tool_guidance_augments_existing_system() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy())
    model = ScriptedModel([_text("hi")])
    await loop.run(
        [{"role": "system", "content": "You are Tico."}, {"role": "user", "content": "q"}],
        model,
    )
    systems = [m for m in model.convos[0] if m.get("role") == "system"]
    assert len(systems) == 1  # merged into the existing one, not duplicated
    assert "You are Tico." in systems[0]["content"]
    assert "find_file" in systems[0]["content"]


async def _system_for_language(language: str | None) -> str:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy(), language=language)
    model = ScriptedModel([_text("hi")])
    await loop.run([{"role": "user", "content": "q"}], model)
    systems = [m for m in model.convos[0] if m.get("role") == "system"]
    return systems[0]["content"]


async def test_language_directive_portuguese() -> None:
    content = await _system_for_language("pt-BR")
    # The directive names the language *and* says it in that language.
    assert "in Portuguese" in content
    assert "Responda sempre em português." in content


async def test_language_directive_english() -> None:
    content = await _system_for_language("en")
    assert "Always write your reply in English." in content
    assert "português" not in content


async def test_unknown_language_tag_is_still_named() -> None:
    content = await _system_for_language("fr-CA")
    assert "fr-CA" in content


async def test_no_language_declared_leaves_only_soft_nudge() -> None:
    content = await _system_for_language(None)
    assert "Always write your reply in" not in content
    assert "user's language" in content.lower()  # the soft nudge still applies


async def test_stops_on_iteration_limit() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy(), max_iterations=2)
    # Model keeps calling a tool; the loop must cap and force a text answer.
    model = ScriptedModel(
        [
            _call("tico-rag_search", {"query": "a"}),
            _call("tico-rag_search", {"query": "b"}),
            _text("final summary"),
        ]
    )
    result = await loop.run([{"role": "user", "content": "q"}], model)
    assert result.stopped_on_limit is True
    assert result.iterations == 2
    # The forced final call was made with no tools offered.
    assert model.tools_seen[-1] == []
    assert result.response["choices"][0]["message"]["content"] == "final summary"


def test_guidance_forbids_asking_the_user_for_a_path() -> None:
    """The whole point of find_file is that the user never transcribes a path."""
    from tico_llm.tools.loop import _TOOL_SYSTEM_GUIDANCE

    text = _TOOL_SYSTEM_GUIDANCE.lower()
    assert "find_file" in text
    # Short and positive on purpose: see _POST_TOOL_GUIDANCE's note. Mentioning
    # refusals here reliably produced them.
    assert "no access" not in text
    assert len(_TOOL_SYSTEM_GUIDANCE) < 200


async def test_missing_required_arguments_returns_self_correction_feedback() -> None:
    class StrictProvider(FakeProvider):
        async def list_tools(self) -> list[ToolSpec]:
            return [
                ToolSpec(
                    name="tico-read_file",
                    provider="tico",
                    raw_name="read_file",
                    input_schema={
                        "type": "object",
                        "properties": {"path": {"type": "string"}},
                        "required": ["path"],
                    },
                )
            ]

    reg = ToolRegistry([StrictProvider()])
    await reg.load()
    loop = ToolLoop(reg, ToolPolicy())
    model = ScriptedModel(
        [
            _call("tico-read_file", {}, call_id="c1"),
            _call("tico-read_file", {"path": "README.md"}, call_id="c2"),
            _text("ok"),
        ]
    )
    result = await loop.run([{"role": "user", "content": "read readme"}], model)
    assert result.iterations == 3
    assert result.steps[0].executed is False
    assert result.steps[0].is_error is True
    assert "missing required argument" in result.steps[0].content_preview
    assert result.steps[1].executed is True


async def test_duplicate_identical_tool_call_is_prevented_across_turns() -> None:
    provider = FakeProvider()
    reg = ToolRegistry([provider])
    await reg.load()
    loop = ToolLoop(reg, ToolPolicy(), detect_loops=True)
    model = ScriptedModel(
        [
            _call("tico-rag_search", {"query": "same"}, call_id="c1"),
            _call("tico-rag_search", {"query": "same"}, call_id="c2"),
            _text("done"),
        ]
    )
    result = await loop.run([{"role": "user", "content": "q"}], model)
    assert len(provider.calls) == 1
    assert result.steps[0].executed is True
    assert result.steps[1].executed is False
    assert result.steps[1].reason == "duplicate tool call prevented"


async def test_thinking_blocks_stripped_from_loop_history_and_lifted_on_final() -> None:
    reg = await _registry()
    loop = ToolLoop(reg, ToolPolicy())
    call_with_think = _call("tico-rag_search", {"query": "x"})
    call_with_think["choices"][0]["message"]["content"] = "<think>secret loop thought</think>"
    model = ScriptedModel(
        [
            call_with_think,
            _text("<think>final thought</think>\nFinal clean answer."),
        ]
    )
    result = await loop.run([{"role": "user", "content": "q"}], model)
    # History passed to turn 2 must NOT contain previous turn's <think> block.
    prev_assistant = [m for m in model.convos[-1] if m.get("role") == "assistant"][0]
    assert prev_assistant.get("content") is None
    assert "reasoning_content" not in prev_assistant
    # Final response has reasoning_content separated and clean visible content.
    final_msg = result.response["choices"][0]["message"]
    assert final_msg["reasoning_content"] == "final thought"
    assert final_msg["content"] == "Final clean answer."


async def test_max_calls_per_turn_caps_parallel_calls() -> None:
    provider = FakeProvider()
    reg = ToolRegistry([provider])
    await reg.load()
    loop = ToolLoop(reg, ToolPolicy(), max_calls_per_turn=1)
    two_calls = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "c1",
                            "type": "function",
                            "function": {"name": "tico-rag_search", "arguments": '{"query":"a"}'},
                        },
                        {
                            "id": "c2",
                            "type": "function",
                            "function": {"name": "tico-rag_search", "arguments": '{"query":"b"}'},
                        },
                    ],
                }
            }
        ]
    }
    model = ScriptedModel([two_calls, _text("answered after 1 call")])
    result = await loop.run([{"role": "user", "content": "q"}], model)
    assert len(provider.calls) == 1
    assert len(result.steps) == 1
