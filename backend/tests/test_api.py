from fastapi.testclient import TestClient

from ego.main import create_app
from ego.memory.inmemory import InMemoryStore


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["llm_provider"] == "fake"
    assert body["memory_backend"] == "inmemory"


def test_note_lifecycle_and_search(client):
    r = client.post(
        "/api/notes",
        json={"title": "Ideias", "content": "# Roteiro\n\nO arco do vilão em Berserk."},
    )
    assert r.status_code == 201
    note = r.json()
    assert note["kind"] == "note"
    assert note["indexed_at"] is not None

    hits = client.get("/api/search", params={"q": "vilão berserk"}).json()
    assert hits[0]["source_id"] == note["id"]
    assert hits[0]["source_title"] == "Ideias"
    assert hits[0]["locator"] == {"section": "Roteiro", "paragraph": 1}

    # Editar o conteúdo reindexa: o texto antigo some da busca.
    r = client.patch(f"/api/notes/{note['id']}", json={"content": "Falar sobre Evangelion."})
    assert r.status_code == 200
    assert client.get("/api/search", params={"q": "berserk"}).json() == []
    assert (
        client.get("/api/search", params={"q": "evangelion"}).json()[0]["source_id"] == note["id"]
    )

    assert [s["id"] for s in client.get("/api/sources").json()] == [note["id"]]

    assert client.delete(f"/api/sources/{note['id']}").status_code == 204
    assert client.get(f"/api/sources/{note['id']}").status_code == 404
    assert client.get("/api/search", params={"q": "evangelion"}).json() == []


def test_missing_note_returns_404(client):
    assert client.patch("/api/notes/nope", json={"title": "x"}).status_code == 404


def test_memory_is_rebuilt_from_db_on_boot(container):
    with TestClient(create_app(container)) as c:
        c.post("/api/notes", json={"title": "N", "content": "Memória persistente no banco."})

    container.memory = InMemoryStore()  # simula reinício: índice vazio, banco intacto

    with TestClient(create_app(container)) as c:
        hits = c.get("/api/search", params={"q": "persistente"}).json()
        assert len(hits) == 1
