import json

import pytest

from ego.chat.citations import CitationRegistry
from ego.db.models import SourceKind
from ego.llm import LLMError, LLMResponse, ToolCall
from tests.pdfgen import make_pdf


def sse(response) -> list[dict]:
    events = []
    for block in response.text.strip().split("\n\n"):
        data = next(line for line in block.splitlines() if line.startswith("data: "))
        events.append(json.loads(data[len("data: ") :]))
    return events


def send(client, conv_id: str, content: str, **extra) -> list[dict]:
    r = client.post(f"/api/conversations/{conv_id}/messages", json={"content": content, **extra})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    return sse(r)


@pytest.fixture
def conv(client) -> str:
    return client.post("/api/conversations", json={}).json()["id"]


@pytest.fixture
def pdf_id(client) -> str:
    pdf = make_pdf(["Guts empunha a Matadora de Dragoes.", "O eclipse marca Guts e Casca."])
    files = {"file": ("berserk.pdf", pdf, "application/pdf")}
    return client.post("/api/sources/pdf", files=files).json()["id"]


def test_answer_cites_initial_context_and_persists(client, conv, pdf_id):
    events = send(client, conv, "o que aconteceu no eclipse?")
    types = [e["type"] for e in events]
    assert types[0] == "user_message" and types[-1] == "assistant_message"
    assert "status" in types

    answer = events[-1]["message"]
    # O fake cita [1], que é o melhor trecho da busca inicial.
    assert answer["content"].endswith("[1]")
    [cite] = answer["citations"]
    assert cite["n"] == 1
    assert cite["source_id"] == pdf_id
    assert cite["source_kind"] == "pdf"
    assert cite["locator"] == {"page": 2}

    detail = client.get(f"/api/conversations/{conv}").json()
    assert detail["title"] == "o que aconteceu no eclipse?"
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][1]["citations"] == answer["citations"]


def test_tool_loop_search_then_read(client, container, conv, pdf_id):
    container.llm.script = [
        LLMResponse(
            tool_calls=[ToolCall(id="a", name="buscar_memoria", arguments={"consulta": "dragoes"})]
        ),
        LLMResponse(
            tool_calls=[
                ToolCall(
                    id="b",
                    name="ler_fonte",
                    arguments={"fonte_id": pdf_id, "pagina_inicial": 1, "pagina_final": 2},
                )
            ]
        ),
        LLMResponse(text="A espada aparece em [1] e o eclipse em [2]."),
    ]
    events = send(client, conv, "fala da espada", active_source_id=pdf_id)

    statuses = [e["text"] for e in events if e["type"] == "status"]
    assert "Buscando “dragoes”" in statuses
    assert any(s.startswith("Lendo “berserk”, págs. 1–2") for s in statuses)

    # Ler a pág. 1 reaproveita o número [1] que a busca já tinha dado a ela.
    answer = events[-1]["message"]
    assert [(c["n"], c["locator"]) for c in answer["citations"]] == [
        (1, {"page": 1}),
        (2, {"page": 2}),
    ]

    # O modelo recebeu os resultados das ferramentas e o contexto da tela.
    last_call = container.llm.calls[-1]
    tool_msgs = [m for m in last_call if m.role == "tool"]
    assert [m.tool_name for m in tool_msgs] == ["buscar_memoria", "ler_fonte"]
    assert "Matadora de Dragoes" in tool_msgs[1].content
    assert f"id={pdf_id}" in container.llm.systems[-1]
    assert "Contexto da tela" in container.llm.systems[-1]


def test_persona_file_overrides_default(client, container, conv, tmp_path):
    persona = tmp_path / "persona.md"
    persona.write_text("Você é um bibliotecário formal.", "utf-8")
    container.settings.persona_file = persona
    send(client, conv, "oi")
    assert container.llm.systems[-1].startswith("Você é um bibliotecário formal.")
    assert "Contexto da tela" not in container.llm.systems[-1]


def test_history_is_sent_on_next_message(client, container, conv):
    send(client, conv, "primeira")
    send(client, conv, "segunda")
    roles = [(m.role, m.content.rsplit("\n\n", 1)[-1]) for m in container.llm.calls[-1]]
    assert roles == [("user", "primeira"), ("assistant", "[fake] primeira"), ("user", "segunda")]


def test_unknown_tool_and_bad_args_do_not_crash(client, container, conv):
    container.llm.script = [
        LLMResponse(tool_calls=[ToolCall(id="a", name="nao_existe", arguments={})]),
        LLMResponse(tool_calls=[ToolCall(id="b", name="ler_fonte", arguments={"x": 1})]),
        LLMResponse(tool_calls=[ToolCall(id="c", name="ler_fonte", arguments={"fonte_id": "zzz"})]),
        LLMResponse(text="ok"),
    ]
    events = send(client, conv, "teste")
    assert events[-1]["message"]["content"] == "ok"
    outputs = [m.content for m in container.llm.calls[-1] if m.role == "tool"]
    assert outputs[0].startswith("Ferramenta desconhecida")
    assert outputs[1].startswith("Argumentos inválidos")
    assert "não existe" in outputs[2]


def test_gives_up_after_max_steps(client, container, conv):
    loop = LLMResponse(tool_calls=[ToolCall(id="x", name="listar_fontes", arguments={})])
    container.llm.script = [loop] * container.settings.chat_max_tool_steps
    events = send(client, conv, "loop")
    assert "não consegui fechar uma resposta" in events[-1]["message"]["content"]


def test_provider_error_is_streamed_and_user_message_kept(client, container, conv, monkeypatch):
    def boom(*a, **k):
        raise LLMError("chave inválida")

    monkeypatch.setattr(container.llm, "complete", boom)
    events = send(client, conv, "oi")
    assert events[-1] == {"type": "error", "detail": "chave inválida"}
    msgs = client.get(f"/api/conversations/{conv}").json()["messages"]
    assert [m["role"] for m in msgs] == ["user"]


def test_conversation_crud(client):
    a = client.post("/api/conversations", json={"title": "Pesquisa"}).json()
    assert a["title"] == "Pesquisa"
    r = client.patch(f"/api/conversations/{a['id']}", json={"title": "Outra"})
    assert r.json()["title"] == "Outra"
    assert [c["id"] for c in client.get("/api/conversations").json()] == [a["id"]]
    assert client.delete(f"/api/conversations/{a['id']}").status_code == 204
    assert client.get(f"/api/conversations/{a['id']}").status_code == 404
    r = client.post(f"/api/conversations/{a['id']}/messages", json={"content": "x"})
    assert r.status_code == 404


def test_citation_registry_dedupes_and_parses_refs():
    reg = CitationRegistry()
    kw = dict(source_id="s", source_title="T", source_kind=SourceKind.note, locator={}, text="abc")
    assert reg.add(**kw) == 1
    assert reg.add(**kw) == 1
    assert reg.add(**{**kw, "text": "outro"}) == 2
    assert reg.add(**{**kw, "text": "mais"}) == 3
    used = reg.used_in("Isso [1, 3]. E nada de [9] ou [x].")
    assert [c.n for c in used] == [1, 3]
