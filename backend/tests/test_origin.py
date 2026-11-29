"""Notas derivadas (geradas pelo EGO ou cópias de anotações) aparecem na busca,
mas sempre depois das anotações do Criador, dos PDFs e das notas dele."""

from ego.llm import LLMResponse, ToolCall
from tests.pdfgen import make_pdf

TEXT = "Volume semanal de treino entre dez e vinte series maximiza a hipertrofia muscular."


def upload_pdf(client, text=TEXT) -> str:
    files = {"file": ("artigo.pdf", make_pdf([text]), "application/pdf")}
    return client.post("/api/sources/pdf", files=files).json()["id"]


def create_ego_note(client, container, title="Resumo do EGO", content=None) -> str:
    """Cria uma nota pelo caminho real: a ferramenta criar_nota do chat."""
    conv = client.post("/api/conversations", json={}).json()["id"]
    # Texto mais "parecido" com a busca do que o próprio PDF: sem prioridade, ganharia.
    content = content or f"{TEXT} {TEXT} hipertrofia volume semanal series."
    container.llm.script = [
        LLMResponse(
            tool_calls=[
                ToolCall(
                    id="c", name="criar_nota", arguments={"titulo": title, "conteudo": content}
                )
            ]
        ),
        LLMResponse(text="ok"),
    ]
    client.post(f"/api/conversations/{conv}/messages", json={"content": "cria"})
    return next(s["id"] for s in client.get("/api/sources").json() if s["title"] == title)


def search(client, q="volume semanal hipertrofia", **params):
    return client.get("/api/search", params={"q": q, "k": 10, **params}).json()


def test_notes_created_by_ego_are_marked(client, container):
    note = create_ego_note(client, container)
    src = client.get(f"/api/sources/{note}").json()
    assert src["meta"]["origin"] == "ego"
    # Notas criadas pelo Criador continuam "user".
    mine = client.post("/api/notes", json={"title": "Minha", "content": "x"}).json()
    assert mine["meta"]["origin"] == "user"


def test_ego_note_always_after_pdf_and_annotations(client, container):
    pdf = upload_pdf(client)
    client.post(
        f"/api/sources/{pdf}/annotations",
        json={"quote": "entre dez e vinte series", "page": 1, "comment": "volume ideal"},
    )
    ego = create_ego_note(client, container)

    hits = search(client)
    order = [(h["source_id"], h["source_origin"]) for h in hits]
    first_derived = next(i for i, (_, o) in enumerate(order) if o != "user")
    # Tudo o que é do Criador (PDF e anotação) vem antes de qualquer nota derivada.
    assert all(o == "user" for _, o in order[:first_derived])
    assert {sid for sid, _ in order[:first_derived]} == {pdf}
    assert order[first_derived] == (ego, "ego")


def test_ego_note_still_appears_when_it_is_the_only_match(client, container):
    upload_pdf(client, "Texto sem relacao nenhuma com o assunto.")
    ego = create_ego_note(client, container, content="Periodizacao ondulatoria diaria.")
    hits = search(client, q="periodizacao ondulatoria")
    assert [h["source_id"] for h in hits] == [ego]


def test_annotations_export_is_derived(client):
    pdf = upload_pdf(client)
    client.post(f"/api/sources/{pdf}/annotations", json={"quote": "volume semanal", "page": 1})
    note = client.post(f"/api/sources/{pdf}/annotations/export").json()
    assert note["meta"]["origin"] == "annotations"
    hits = search(client)
    assert hits[-1]["source_id"] == note["id"]


def test_user_can_adopt_or_demote_a_note(client, container):
    upload_pdf(client)
    ego = create_ego_note(client, container)
    assert search(client)[0]["source_origin"] == "user"

    # "Tornar minha": a nota passa a competir de igual para igual (aqui, vence o PDF).
    r = client.patch(f"/api/sources/{ego}", json={"origin": "user"})
    assert r.status_code == 200 and r.json()["meta"]["origin"] == "user"
    assert search(client)[0]["source_id"] == ego

    client.patch(f"/api/sources/{ego}", json={"origin": "ego"})
    assert search(client)[0]["source_id"] != ego


def test_pdf_origin_cannot_change(client):
    pdf = upload_pdf(client)
    assert client.patch(f"/api/sources/{pdf}", json={"origin": "ego"}).status_code == 400


def test_chat_context_labels_and_citations_carry_origin(client, container):
    pdf = upload_pdf(client)
    ego = create_ego_note(client, container)
    conv = client.post("/api/conversations", json={}).json()["id"]
    container.llm.script = [LLMResponse(text="Segundo o artigo [1] e o resumo [2].")]
    r = client.post(
        f"/api/conversations/{conv}/messages", json={"content": "volume semanal hipertrofia"}
    )
    context = container.llm.calls[-1][-1].content
    pdf_line = next(line for line in context.splitlines() if "PDF, fonte original" in line)
    ego_line = next(line for line in context.splitlines() if "gerada pelo EGO" in line)
    assert context.index(pdf_line) < context.index(ego_line)  # PDF numerado antes

    last = [line for line in r.text.splitlines() if '"assistant_message"' in line][-1]
    assert '"source_origin": "user"' in last and '"source_origin": "ego"' in last
    assert pdf and ego


def test_derived_citation_dropped_when_grouped_with_originals():
    from ego.chat.citations import CitationRegistry
    from ego.db.models import SourceKind, SourceOrigin

    reg = CitationRegistry()
    base = {"source_title": "t", "locator": {}, "source_kind": SourceKind.note}
    reg.add(source_id="pdf", text="a", **{**base, "source_kind": SourceKind.pdf})  # 1
    reg.add(source_id="ego", text="b", source_origin=SourceOrigin.ego, **base)  # 2
    reg.add(source_id="mine", text="c", **base)  # 3
    reg.add(source_id="ego2", text="d", source_origin=SourceOrigin.annotations, **base)  # 4

    text = "Fato [1, 2]. Outro [2]. Mais [3,4]. Só derivadas [2, 4]. Nada [9]."
    assert reg.prefer_originals(text) == (
        "Fato [1]. Outro [2]. Mais [3]. Só derivadas [2, 4]. Nada [9]."
    )


def test_chat_answer_drops_ego_citation_next_to_pdf(client, container):
    pdf = upload_pdf(client)
    ego = create_ego_note(client, container)
    conv = client.post("/api/conversations", json={}).json()["id"]
    container.llm.script = [LLMResponse(text="O volume ideal é 10 a 20 séries [1, 2].")]
    r = client.post(
        f"/api/conversations/{conv}/messages", json={"content": "volume semanal hipertrofia"}
    )
    last = [line for line in r.text.splitlines() if '"assistant_message"' in line][-1]
    assert "[1]." in last and "[1, 2]" not in last
    assert f'"source_id": "{pdf}"' in last and f'"source_id": "{ego}"' not in last
