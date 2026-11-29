from fastapi.testclient import TestClient

from ego.main import create_app
from ego.memory.chunking import chunk_pages
from ego.memory.inmemory import InMemoryStore
from tests.pdfgen import make_pdf


def upload(client, data: bytes, name: str = "livro.pdf"):
    return client.post("/api/sources/pdf", files={"file": (name, data, "application/pdf")})


def test_upload_pdf_indexes_by_page_and_serves_file(client, settings):
    pdf = make_pdf(["Capitulo um sobre dragoes.", "", "O eclipse acontece aqui."])
    r = upload(client, pdf)
    assert r.status_code == 201, r.text
    src = r.json()
    assert src["kind"] == "pdf"
    assert src["title"] == "livro"
    assert src["meta"] == {
        "original_filename": "livro.pdf",
        "page_count": 3,
        "pages_without_text": [2],
    }
    assert src["created_at"].endswith("Z") or "+00:00" in src["created_at"]

    hits = client.get("/api/search", params={"q": "eclipse"}).json()
    assert hits[0]["source_id"] == src["id"]
    assert hits[0]["source_kind"] == "pdf"
    assert hits[0]["locator"] == {"page": 3}

    f = client.get(f"/api/sources/{src['id']}/file")
    assert f.status_code == 200
    assert f.headers["content-type"] == "application/pdf"
    assert f.content == pdf

    # PDF não pode ser editado como nota, mas pode ser renomeado.
    assert client.patch(f"/api/notes/{src['id']}", json={"content": "x"}).status_code == 400
    r = client.patch(f"/api/sources/{src['id']}", json={"title": "Berserk vol. 1"})
    assert r.json()["title"] == "Berserk vol. 1"

    client.delete(f"/api/sources/{src['id']}")
    assert not (settings.files_dir / f"{src['id']}.pdf").exists()
    assert client.get(f"/api/sources/{src['id']}/file").status_code == 404
    assert client.get("/api/search", params={"q": "eclipse"}).json() == []


def test_pdf_title_comes_from_metadata(client):
    r = upload(client, make_pdf(["texto"], title="Manual do Guts"))
    assert r.json()["title"] == "Manual do Guts"


def test_rejects_non_pdf(client):
    r = upload(client, b"isso nao e um pdf", name="x.pdf")
    assert r.status_code == 415


def test_rejects_corrupted_pdf(client, settings):
    r = upload(client, b"%PDF-1.4 lixo sem estrutura")
    assert r.status_code == 422
    assert client.get("/api/sources").json() == []
    assert list(settings.files_dir.iterdir()) == []


def test_note_has_no_file(client):
    note = client.post("/api/notes", json={"title": "n", "content": ""}).json()
    assert client.get(f"/api/sources/{note['id']}/file").status_code == 404


def test_pdf_reindexed_on_boot(container):
    with TestClient(create_app(container)) as c:
        upload(c, make_pdf(["Griffith e a Mao de Deus."]))
    container.memory = InMemoryStore()  # simula reinício: índice vazio, banco intacto
    with TestClient(create_app(container)) as c:
        assert c.get("/api/search", params={"q": "griffith"}).json()[0]["locator"] == {"page": 1}


def test_chunk_pages_keeps_page_and_overlaps():
    long_page = " ".join(f"Frase numero {i}." for i in range(200))
    chunks = chunk_pages(["curta", long_page], max_chars=300, overlap=60)
    assert chunks[0].text == "curta" and chunks[0].locator == {"page": 1}
    rest = chunks[1:]
    assert len(rest) > 5
    assert all(c.locator == {"page": 2} for c in rest)
    assert all(len(c.text) <= 300 for c in rest)
    # Corta em fim de frase e repete um pedaço do trecho anterior.
    assert rest[0].text.endswith(".")
    assert rest[1].text.split()[0] in rest[0].text
    # Nada se perde: a última frase está no último trecho.
    assert rest[-1].text.endswith("Frase numero 199.")


def test_chunk_pages_skips_empty_pages():
    assert chunk_pages(["", "   ", "a"])[0].locator == {"page": 3}
