import json

import pytest

from ego.llm import LLMResponse, ToolCall
from tests.pdfgen import make_pdf

NOTE = "# Introdução\n\nA hipertrofia é complexa.\n\n# Métodos\n\nRevisamos estudos."


def events_of(r) -> list[dict]:
    return [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]


@pytest.fixture
def note(client) -> str:
    return client.post("/api/notes", json={"title": "Artigo", "content": NOTE}).json()["id"]


@pytest.fixture
def conv(client) -> str:
    return client.post("/api/conversations", json={}).json()["id"]


def ask(client, container, conv, script, content="melhora", **extra):
    container.llm.script = script
    r = client.post(f"/api/conversations/{conv}/messages", json={"content": content, **extra})
    return events_of(r)


def propose_call(**args):
    return LLMResponse(tool_calls=[ToolCall(id="p", name="propor_edicao", arguments=args)])


def test_snippet_proposal_flow(client, container, conv, note):
    events = ask(
        client,
        container,
        conv,
        [
            propose_call(
                nota_id=note,
                trecho_original="A hipertrofia é complexa.",
                texto_novo="A hipertrofia muscular depende de volume e intensidade.",
                justificativa="Mais específico.",
            ),
            LLMResponse(text="Propus uma introdução mais específica."),
        ],
        active_source_id=note,
    )
    [created] = [e for e in events if e["type"] == "proposal_created"]
    assert created["note_id"] == note and created["note_title"] == "Artigo"

    # A nota NÃO muda até aceitar.
    assert client.get(f"/api/sources/{note}").json()["content"] == NOTE

    [p] = client.get(f"/api/notes/{note}/proposals").json()
    assert p["justification"] == "Mais específico."
    assert p["current_content"] == NOTE
    assert "depende de volume e intensidade" in p["proposed_content"]
    assert p["problem"] is None

    r = client.post(f"/api/proposals/{p['id']}/accept")
    assert r.status_code == 200
    assert "depende de volume e intensidade" in r.json()["content"]
    assert client.get(f"/api/notes/{note}/proposals").json() == []
    # O texto aceito entra na memória.
    assert client.get("/api/search", params={"q": "intensidade"}).json()[0]["source_id"] == note
    # Aceitar de novo não é possível.
    assert client.post(f"/api/proposals/{p['id']}/accept").status_code == 409


def test_snippet_survives_other_edits_but_not_its_own(client, container, conv, note):
    ask(
        client,
        container,
        conv,
        [
            propose_call(
                nota_id=note,
                trecho_original="Revisamos estudos.",
                texto_novo="Revisamos 12 estudos.",
                justificativa="x",
            ),
            LLMResponse(text="ok"),
        ],
    )
    [p] = client.get(f"/api/notes/{note}/proposals").json()

    # Editar outra parte da nota: a proposta continua aplicável.
    client.patch(f"/api/notes/{note}", json={"content": NOTE.replace("complexa", "difícil")})
    [p] = client.get(f"/api/notes/{note}/proposals").json()
    assert p["problem"] is None
    assert "difícil" in p["proposed_content"] and "12 estudos" in p["proposed_content"]

    # Apagar o trecho alvo: a proposta fica inaplicável e aceitar dá conflito.
    client.patch(f"/api/notes/{note}", json={"content": "Tudo novo."})
    [p] = client.get(f"/api/notes/{note}/proposals").json()
    assert p["proposed_content"] is None and "modificado" in p["problem"]
    assert client.post(f"/api/proposals/{p['id']}/accept").status_code == 409
    assert client.post(f"/api/proposals/{p['id']}/reject").status_code == 204
    assert client.get(f"/api/notes/{note}/proposals").json() == []


def test_full_rewrite_requires_unchanged_note(client, container, conv, note):
    ask(
        client,
        container,
        conv,
        [
            propose_call(nota_id=note, texto_novo="# Novo\n\nTexto todo novo.", justificativa="x"),
            LLMResponse(text="ok"),
        ],
    )
    [p] = client.get(f"/api/notes/{note}/proposals").json()
    assert p["original_snippet"] is None
    assert p["proposed_content"] == "# Novo\n\nTexto todo novo."

    client.patch(f"/api/notes/{note}", json={"content": NOTE + "\n\nMais."})
    [p] = client.get(f"/api/notes/{note}/proposals").json()
    assert p["proposed_content"] is None
    assert client.post(f"/api/proposals/{p['id']}/accept").status_code == 409


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ({"trecho_original": "não existe"}, "não foi encontrado"),
        ({"trecho_original": "#"}, "mais de uma vez"),
        ({"texto_novo": NOTE}, "igual ao atual"),
    ],
)
def test_bad_proposals_go_back_to_the_model(client, container, conv, note, args, expected):
    call = {"nota_id": note, "texto_novo": "novo", "justificativa": "x", **args}
    events = ask(client, container, conv, [propose_call(**call), LLMResponse(text="ok")])
    assert not [e for e in events if e["type"] == "proposal_created"]
    tool_out = [m for m in container.llm.calls[-1] if m.role == "tool"][0].content
    assert tool_out.startswith("Proposta recusada") and expected in tool_out
    assert client.get(f"/api/notes/{note}/proposals").json() == []


def test_pdfs_cannot_receive_proposals(client, container, conv):
    pdf = client.post(
        "/api/sources/pdf", files={"file": ("a.pdf", make_pdf(["texto"]), "application/pdf")}
    ).json()["id"]
    ask(
        client,
        container,
        conv,
        [
            propose_call(nota_id=pdf, texto_novo="x", justificativa="x"),
            LLMResponse(text="ok"),
        ],
    )
    tool_out = [m for m in container.llm.calls[-1] if m.role == "tool"][0].content
    assert "só leitura" in tool_out
    assert client.get(f"/api/notes/{pdf}/proposals").status_code == 400


def test_create_note_tool(client, container, conv):
    events = ask(
        client,
        container,
        conv,
        [
            LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="c",
                        name="criar_nota",
                        arguments={
                            "titulo": "Rascunho: hipertrofia",
                            "conteudo": "# Rascunho\n\nTexto (Schoenfeld, pág. 3).",
                        },
                    )
                ]
            ),
            LLMResponse(text="Criei o rascunho."),
        ],
    )
    [ev] = [e for e in events if e["type"] == "note_created"]
    note = client.get(f"/api/sources/{ev['note_id']}").json()
    assert note["title"] == "Rascunho: hipertrofia"
    assert "(Schoenfeld, pág. 3)" in note["content"]


def test_deleting_note_removes_its_proposals(client, container, conv, note):
    ask(
        client,
        container,
        conv,
        [
            propose_call(
                nota_id=note,
                trecho_original="Revisamos estudos.",
                texto_novo="y",
                justificativa="x",
            ),
            LLMResponse(text="ok"),
        ],
    )
    [p] = client.get(f"/api/notes/{note}/proposals").json()
    client.delete(f"/api/sources/{note}")
    assert client.post(f"/api/proposals/{p['id']}/accept").status_code == 404


def test_writing_tools_and_rules_reach_the_model(client, container, conv, note, monkeypatch):
    seen_tools: list[set[str]] = []
    original = container.llm.complete

    def spy(messages, *, system=None, tools=None, max_tokens=2048):
        seen_tools.append({t.name for t in tools or []})
        return original(messages, system=system, tools=tools, max_tokens=max_tokens)

    monkeypatch.setattr(container.llm, "complete", spy)
    ask(client, container, conv, [LLMResponse(text="ok")])
    assert {"propor_edicao", "criar_nota"} <= seen_tools[-1]
    assert "propor_edicao" in container.llm.systems[-1]
