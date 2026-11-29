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


def _gemini_without_network():
    from google.genai import types

    from ego.llm.gemini_provider import GeminiProvider

    p = object.__new__(GeminiProvider)  # sem cliente: só a conversão é testada
    p._types = types
    p.model = "gemini-principal"
    p.fallback_model = None
    p._sleep = lambda s: None
    p._clock = lambda: 0.0
    p._primary_down_until = 0.0
    return p, types


def test_gemini_tool_results_keep_api_ids_and_group():
    p, types = _gemini_without_network()
    msgs = [
        Message(role="user", content="oi"),
        Message(
            role="assistant",
            tool_calls=[
                ToolCall(id="api-1", name="a", arguments={}),
                ToolCall(id="ego-xyz", name="b", arguments={}),
            ],
        ),
        Message(role="tool", tool_call_id="api-1", tool_name="a", content="r1"),
        Message(role="tool", tool_call_id="ego-xyz", tool_name="b", content="r2"),
    ]
    out = p._to_api(msgs)
    assert [c.role for c in out] == ["user", "model", "user"]
    responses = [part.function_response for part in out[2].parts]
    assert [(r.id, r.name, r.response) for r in responses] == [
        ("api-1", "a", {"result": "r1"}),
        (None, "b", {"result": "r2"}),  # id gerado por nós não vai para a API
    ]


def test_gemini_skips_thought_parts(monkeypatch):
    p, types = _gemini_without_network()
    content = types.Content(
        role="model",
        parts=[
            types.Part(text="raciocínio interno", thought=True),
            types.Part(text="Resposta final."),
        ],
    )
    resp = types.GenerateContentResponse(candidates=[types.Candidate(content=content)])

    class FakeModels:
        def generate_content(self, **kw):
            return resp

    p._client = type("C", (), {"models": FakeModels()})()
    out = p.complete([Message(role="user", content="oi")])
    assert out.text == "Resposta final."
    assert out.raw is content  # reenviado inteiro (com assinaturas) na próxima rodada


class _ApiError(Exception):
    def __init__(self, code):
        super().__init__(f"HTTP {code}")
        self.code = code


def _gemini_with_responses(outcomes):
    """Cliente falso: cada chamada levanta o erro ou devolve a resposta da lista."""
    p, types = _gemini_without_network()
    ok = types.GenerateContentResponse(
        candidates=[
            types.Candidate(content=types.Content(role="model", parts=[types.Part(text="ok")]))
        ]
    )
    calls = []

    class FakeModels:
        def generate_content(self, **kw):
            calls.append(1)
            out = outcomes.pop(0)
            if isinstance(out, Exception):
                raise out
            return ok

    p._client = type("C", (), {"models": FakeModels()})()
    return p, calls


def test_gemini_retries_temporary_errors():
    p, calls = _gemini_with_responses([_ApiError(503), _ApiError(429), "ok"])
    assert p.complete([Message(role="user", content="oi")]).text == "ok"
    assert len(calls) == 3


def test_gemini_gives_up_after_retries_with_friendly_message():
    p, calls = _gemini_with_responses([_ApiError(503)] * 4)
    with pytest.raises(LLMError, match="sobrecarregado"):
        p.complete([Message(role="user", content="oi")])
    assert len(calls) == 4


def test_gemini_does_not_retry_auth_errors():
    p, calls = _gemini_with_responses([_ApiError(401)])
    with pytest.raises(LLMError, match="chave inválida"):
        p.complete([Message(role="user", content="oi")])
    assert len(calls) == 1


def test_gemini_falls_back_to_reserve_model_when_overloaded():
    # Com reserva: o principal tem uma tentativa só; o reserva tem as repetições.
    p, calls = _gemini_with_responses([_ApiError(503), _ApiError(503), "ok"])
    p.fallback_model = "reserva"
    assert p.complete([Message(role="user", content="oi")]).text == "ok"
    assert len(calls) == 3


def test_gemini_timeout_also_falls_back():
    p, calls = _gemini_with_responses([httpx.ReadTimeout("lento"), "ok"])
    p.fallback_model = "reserva"
    assert p.complete([Message(role="user", content="oi")]).text == "ok"
    assert len(calls) == 2


def test_gemini_reserve_is_not_used_for_non_temporary_errors():
    p, calls = _gemini_with_responses([_ApiError(404), "ok"])
    p.fallback_model = "reserva"
    with pytest.raises(LLMError, match="modelo não encontrado"):
        p.complete([Message(role="user", content="oi")])
    assert len(calls) == 1


def test_gemini_sticks_to_reserve_for_a_while_after_overload():
    p, calls = _gemini_with_responses([_ApiError(503), "ok", "ok"])
    p.fallback_model = "reserva"
    used = []
    original = p._generate
    p._generate = lambda model, c, cfg, **kw: used.append(model) or original(model, c, cfg, **kw)
    p.complete([Message(role="user", content="1")])
    p.complete([Message(role="user", content="2")])  # dentro do cooldown: direto no reserva
    assert used == ["gemini-principal", "reserva", "reserva"]
    assert len(calls) == 3
