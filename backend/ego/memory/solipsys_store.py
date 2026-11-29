"""Adaptador: o Solipsys como memória do EGO.

Busca híbrida (sentido via embeddings multilíngues locais + palavra exata via
SQLite FTS5), índice persistente em disco e fingerprints para que o boot só
reindexe o que mudou.
"""

import logging
from pathlib import Path

from ego.memory.base import ChunkIn, SearchHit

log = logging.getLogger(__name__)


class SolipsysMemory:
    name = "solipsys"
    persistent = True

    def __init__(
        self,
        base_path: Path,
        model: str | None = None,
        models_dir: Path | None = None,
        embedder=None,
    ) -> None:
        from solipsys import DEFAULT_MODEL, FastEmbedEmbedder, SolipsysStore

        if embedder is None:
            embedder = FastEmbedEmbedder(
                model or DEFAULT_MODEL, cache_dir=str(models_dir) if models_dir else None
            )
        base_path.mkdir(parents=True, exist_ok=True)
        self._store = SolipsysStore(str(base_path), embedder=embedder)
        self.model = getattr(embedder, "model_name", embedder.name)

    def index(
        self,
        source_id: str,
        chunks: list[ChunkIn],
        tags: list[str] | None = None,
        *,
        context: str | None = None,
        fingerprint: str | None = None,
    ) -> int:
        return self._store.index(
            source_id, chunks, tags=tags, context=context, fingerprint=fingerprint
        )

    def delete(self, source_id: str) -> None:
        self._store.delete(source_id)

    def fingerprints(self) -> dict[str, str | None]:
        return self._store.fingerprints()

    def search(
        self,
        query: str,
        k: int = 5,
        source_ids: list[str] | None = None,
        *,
        max_per_source: int | None = None,
    ) -> list[SearchHit]:
        hits = self._store.search(query, k=k, source_ids=source_ids, max_per_source=max_per_source)
        return [
            SearchHit(
                source_id=h.source_id,
                text=h.text,
                locator=h.locator,
                score=h.score,
                matched_by=h.matched_by,
            )
            for h in hits
        ]

    def close(self) -> None:
        self._store.close()
