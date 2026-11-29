"""Memória persistente (Solipsys) dentro do app, com embedder offline."""

import pytest
from fastapi.testclient import TestClient
from solipsys import HashEmbedder

from ego.core.container import build_container
from ego.llm.fake import FakeProvider
from ego.main import create_app
from ego.memory.solipsys_store import SolipsysMemory
from tests.pdfgen import make_pdf


class CountingMemory(SolipsysMemory):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.indexed: list[str] = []

    def index(self, source_id, chunks, tags=None, **kw):
        self.indexed.append(source_id)
        return super().index(source_id, chunks, tags, **kw)


def make_memory(settings) -> CountingMemory:
    return CountingMemory(settings.memory_dir, embedder=HashEmbedder(dim=64))


@pytest.fixture
def boot(settings):
    """Sobe o app com memória Solipsys; cada chamada simula um novo processo."""
    opened = []

    def _boot():
        memory = make_memory(settings)
        opened.append(memory)
        c = build_container(settings, llm=FakeProvider(), memory=memory)
        return TestClient(create_app(c)), memory

    yield _boot


def test_restart_only_reindexes_what_changed(boot, settings):
    client, mem = boot()
    with client:
        note = client.post("/api/notes", json={"title": "Treino", "content": "Volume semanal."})
        note_id = note.json()["id"]
        pdf = client.post(
            "/api/sources/pdf",
            files={"file": ("art.pdf", make_pdf(["Hipertrofia regional do quadriceps."]), "x")},
        ).json()["id"]
    assert set(mem.indexed) == {note_id, pdf}

    # Reinício sem mudanças: nada é reindexado e a busca continua funcionando.
    client, mem = boot()
    with client:
        assert mem.indexed == []
        hits = client.get("/api/search", params={"q": "hipertrofia regional"}).json()
        assert hits[0]["source_id"] == pdf
        assert "keyword" in hits[0]["matched_by"]


def test_restart_reindexes_changed_and_drops_orphans(boot, settings):
    client, mem = boot()
    with client:
        a = client.post("/api/notes", json={"title": "A", "content": "alfa"}).json()["id"]
        b = client.post("/api/notes", json={"title": "B", "content": "beta"}).json()["id"]

    # Fora do app: uma nota muda no banco e outra some.
    c = build_container(settings, llm=FakeProvider(), memory=make_memory(settings))
    from ego.db.models import Source

    with c.sessions() as db:
        db.get(Source, a).content = "alfa editada"
        db.delete(db.get(Source, b))
        db.commit()
    c.memory.close()

    client, mem = boot()
    with client:
        assert mem.indexed == [a]
        assert mem.fingerprints().keys() == {a}
        assert client.get("/api/search", params={"q": "editada"}).json()[0]["source_id"] == a


def test_rename_makes_title_searchable(boot):
    client, _ = boot()
    with client:
        pdf = client.post(
            "/api/sources/pdf", files={"file": ("x.pdf", make_pdf(["Resultados do estudo."]), "x")}
        ).json()["id"]
        assert client.get("/api/search", params={"q": "Schoenfeld"}).json() == []
        client.patch(f"/api/sources/{pdf}", json={"title": "Schoenfeld 2017 meta-analise"})
        hit = client.get("/api/search", params={"q": "Schoenfeld"}).json()[0]
        assert hit["source_id"] == pdf
        assert hit["text"] == "Resultados do estudo."  # título ajuda, mas não entra no texto


def test_search_per_source_spreads_results(boot):
    client, _ = boot()
    with client:
        big = make_pdf([f"hipertrofia hipertrofia hipertrofia {i}" for i in range(6)])
        client.post("/api/sources/pdf", files={"file": ("big.pdf", big, "x")})
        for name in ("a", "b"):
            pdf = make_pdf([f"um estudo {name} com alguma hipertrofia observada ao final"])
            client.post("/api/sources/pdf", files={"file": (f"{name}.pdf", pdf, "x")})

        plain = client.get("/api/search", params={"q": "hipertrofia", "k": 3}).json()
        spread = client.get(
            "/api/search", params={"q": "hipertrofia", "k": 3, "per_source": 1}
        ).json()
        assert len({h["source_id"] for h in plain}) == 1
        assert len({h["source_id"] for h in spread}) == 3
