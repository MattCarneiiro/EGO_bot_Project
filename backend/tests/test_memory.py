from ego.memory.base import ChunkIn
from ego.memory.chunking import chunk_markdown
from ego.memory.inmemory import InMemoryStore


def test_chunk_markdown_tracks_section_and_paragraph():
    text = "Intro solta.\n\n# Parte A\n\nPrimeiro.\n\nSegundo.\n\n## Parte B\nDireto no título."
    chunks = chunk_markdown(text, max_chars=10)
    assert [(c.text, c.locator) for c in chunks] == [
        ("Intro solta.", {"section": "", "paragraph": 1}),
        ("Primeiro.", {"section": "Parte A", "paragraph": 1}),
        ("Segundo.", {"section": "Parte A", "paragraph": 2}),
        ("Direto no título.", {"section": "Parte B", "paragraph": 1}),
    ]


def test_chunk_markdown_groups_short_paragraphs():
    chunks = chunk_markdown("# S\n\num\n\ndois\n\ntrês")
    assert len(chunks) == 1
    assert chunks[0].locator == {"section": "S", "paragraph": 1}


def test_inmemory_index_replaces_and_filters():
    m = InMemoryStore()
    m.index("a", [ChunkIn(text="gato preto"), ChunkIn(text="cachorro")])
    m.index("b", [ChunkIn(text="gato branco")])
    assert {h.source_id for h in m.search("gato")} == {"a", "b"}
    assert [h.source_id for h in m.search("gato", source_ids=["b"])] == ["b"]

    m.index("a", [ChunkIn(text="peixe")])
    assert [h.source_id for h in m.search("gato")] == ["b"]
    assert m.search("gato")[0].score == 1.0

    m.delete("b")
    assert m.search("gato") == []


def test_inmemory_ignores_accents_and_case():
    m = InMemoryStore()
    m.index("a", [ChunkIn(text="Ação e Reação")])
    assert m.search("acao")[0].source_id == "a"
