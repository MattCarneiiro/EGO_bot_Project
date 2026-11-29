"""Testa a tradução de mensagens para cada provedor, sem rede."""

import httpx
import pytest

from ego.core.config import Settings
from ego.llm import LLMError, Message, ToolCall, ToolSpec, build_provider
from ego.llm.anthropic_provider import AnthropicProvider
from ego.llm.ollama_provider import OllamaProvider

CONVERSATION = [
    Message(role="user", content="lê minha nota"),
    Message(
        role="assistant",
        content="Vou ler.",
        tool_calls=[
            ToolCall(id="t1", name="ler_fonte", arguments={"id": "n1"}),
            ToolCall(id="t2", name="ler_fonte", arguments={"id": "n2"}),
        ],
    ),
    Message(role="tool", tool_call_id="t1", tool_name="ler_fonte", content="texto 1"),
    Message(role="tool", tool_call_id="t2", tool_name="ler_fonte", content="texto 2"),
]


def test_anthropic_groups_tool_results_in_one_user_turn():
    out = AnthropicProvider._to_api(CONVERSATION)
    assert [m["role"] for m in out] == ["user", "assistant", "user"]
    assert out[1]["content"][1] == {
        "type": "tool_use",
        "id": "t1",
        "name": "ler_fonte",
        "input": {"id": "n1"},
    }
    assert [b["tool_use_id"] for b in out[2]["content"]] == ["t1", "t2"]


def test_ollama_roundtrip_with_tool_call():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.read()
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [{"function": {"name": "buscar", "arguments": {"q": "x"}}}],
                }
            },
        )

    p = OllamaProvider(base_url="http://ollama", model="m")
    p._http = httpx.Client(base_url="http://ollama", transport=httpx.MockTransport(handler))
    resp = p.complete(CONVERSATION, system="sys", tools=[ToolSpec(name="buscar", description="d")])
    assert resp.tool_calls[0].name == "buscar"
    assert resp.tool_calls[0].arguments == {"q": "x"}
    assert b'"role":"system"' in seen["body"].replace(b" ", b"")


def test_build_provider_requires_key():
    with pytest.raises(LLMError):
        build_provider(Settings(_env_file=None, llm_provider="anthropic"))


def test_build_provider_default_is_fake():
    p = build_provider(Settings(_env_file=None))
    assert p.name == "fake"
    assert p.complete([Message(role="user", content="oi")]).text == "[fake] oi"
