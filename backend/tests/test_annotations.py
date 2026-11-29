import json

import pytest
from fastapi.testclient import TestClient

from ego.llm import LLMResponse, ToolCall
from ego.main import create_app
from ego.memory.inmemory import InMemoryStore
from tests.pdfgen import make_pdf


@pytest.fixture
def pdf(client) -> str:
    data = make_pdf(
        [
            "A hipertrofia regional depende do exercicio escolhido.",
            "Treinar alongado gerou mais crescimento nos isquiotibiais.",
        ]
    )
    files = {"file": ("artigo.pdf", data, "application/pdf")}
    return client.post("/api/sources/pdf", files=files).json()["id"]


def annotate(client, pdf, **body):
    return client.post(f"/api/sources/{pdf}/annotations", json=body)


def test_create_list_update_delete(client, pdf):
    r = annotate(client, pdf, quote="  Treinar   alongado gerou  ", page=2, color="green")
    assert r.status_code == 201, r.text
    ann = r.json()
    assert ann["quote"] == "Treinar alongado gerou"  # espaços normalizados
    assert ann["color"] == "green" and ann["comment"] == ""

    r = client.patch(f"/api/annotations/{ann['id']}", json={"comment": "Usar na introdução"})
    assert r.json()["comment"] == "Usar na introdução"

    annotate(client, pdf, quote="hipertrofia regional", page=1)
    listed = client.get(f"/api/sources/{pdf}/annotations").json()
    assert [a["page"] for a in listed] == [1, 2]  # ordenadas por página

    everything = client.get("/api/annotations").json()
    assert {a["source_title"] for a in everything} == {"artigo"}

    assert client.delete(f"/api/annotations/{ann['id']}").status_code == 204
    assert len(client.get(f"/api/sources/{pdf}/annotations").json()) == 1
    assert client.delete(f"/api/annotations/{ann['id']}").status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"quote": "   ", "page": 1},
        {"quote": "x", "page": 3},  # o PDF tem 2 páginas
        {"quote": "x"},  # PDF exige página
        {"quote": "x" * 5001, "page": 1},
    ],
)
def test_validation(client, pdf, body):
    assert annotate(client, pdf, **body).status_code in (400, 422)


def test_unknown_source_is_404(client):
    assert annotate(client, "nope", quote="x", page=1).status_code == 404
    assert client.get("/api/sources/nope/annotations").status_code == 404


def test_annotations_are_searchable_and_point_to_page(client, pdf):
    ann = annotate(
        client, pdf, quote="Treinar alongado gerou", page=2, comment="periodização futura"
    ).json()
    hits = client.get("/api/search", params={"q": "periodização"}).json()
    [hit] = hits
    assert hit["source_id"] == pdf  # aparece como a fonte dona, não como "#ann"
    assert hit["locator"] == {"page": 2, "annotation_id": ann["id"]}
    assert hit["text"] == "periodização futura\n\n“Treinar alongado gerou”"

    # Editar o comentário reindexa; apagar tira da busca.
    client.patch(f"/api/annotations/{ann['id']}", json={"comment": "volume"})
    assert client.get("/api/search", params={"q": "periodização"}).json() == []
    client.delete(f"/api/annotations/{ann['id']}")
    assert client.get("/api/search", params={"q": "volume"}).json() == []


def test_per_source_limit_counts_pdf_and_its_annotations_together(client, pdf):
    annotate(client, pdf, quote="hipertrofia regional", page=1, comment="hipertrofia chave")
    annotate(client, pdf, quote="Treinar alongado gerou", page=2, comment="hipertrofia extra")
    hits = client.get("/api/search", params={"q": "hipertrofia", "k": 5, "per_source": 2}).json()
    assert len(hits) == 2
    # As anotações sobem no ranking (o Criador marcou como importante).
    assert all("annotation_id" in h["locator"] for h in hits)


def test_deleting_source_removes_annotations_from_memory(client, container, pdf):
    annotate(client, pdf, quote="hipertrofia regional", page=1, comment="importante")
    client.delete(f"/api/sources/{pdf}")
    assert container.memory.fingerprints() == {}
    assert client.get("/api/annotations").json() == []


def test_annotations_survive_restart(container):
    with TestClient(create_app(container)) as c:
        pdf = c.post(
            "/api/sources/pdf", files={"file": ("a.pdf", make_pdf(["texto"]), "application/pdf")}
        ).json()["id"]
        annotate(c, pdf, quote="texto", page=1, comment="lembrar disso")
    container.memory = InMemoryStore()
    with TestClient(create_app(container)) as c:
        assert c.get("/api/search", params={"q": "lembrar"}).json()[0]["source_id"] == pdf


def test_export_note(client, pdf):
    annotate(client, pdf, quote="Treinar alongado gerou", page=2, comment="Citar no artigo")
    annotate(client, pdf, quote="hipertrofia regional", page=1)
    r = client.post(f"/api/sources/{pdf}/annotations/export")
    assert r.status_code == 201
    note = r.json()
    assert note["kind"] == "note"
    assert note["title"] == "Anotações — artigo"
    assert note["content"] == (
        "# Anotações — artigo\n\n"
        "> “hipertrofia regional”\n> — artigo, pág. 1\n\n"
        "> “Treinar alongado gerou”\n> — artigo, pág. 2\n\n"
        "Citar no artigo\n"
    )


def test_export_without_annotations_is_400(client, pdf):
    assert client.post(f"/api/sources/{pdf}/annotations/export").status_code == 400


def test_chat_tool_lists_annotations_with_citations(client, container, pdf):
    ann = annotate(
        client, pdf, quote="Treinar alongado gerou", page=2, comment="ponto-chave"
    ).json()
    conv = client.post("/api/conversations", json={}).json()["id"]
    container.llm.script = [
        LLMResponse(tool_calls=[ToolCall(id="t", name="listar_anotacoes", arguments={})]),
        LLMResponse(text="Você destacou isso [1]."),
    ]
    r = client.post(f"/api/conversations/{conv}/messages", json={"content": "o que eu marquei?"})
    events = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]
    assert "Lendo suas anotações" in [e.get("text") for e in events]
    tool_out = [m for m in container.llm.calls[-1] if m.role == "tool"][0].content
    assert "Comentário do Criador: ponto-chave" in tool_out
    [cite] = events[-1]["message"]["citations"]
    assert cite["locator"] == {"page": 2, "annotation_id": ann["id"]}
