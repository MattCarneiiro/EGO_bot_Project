import math
import re
import unicodedata
from collections import Counter

from ego.memory.base import ChunkIn, SearchHit


def _tokens(text: str) -> list[str]:
    norm = unicodedata.normalize("NFKD", text.lower())
    norm = "".join(c for c in norm if not unicodedata.combining(c))
    return [t for t in re.findall(r"\w+", norm) if len(t) > 2]


class InMemoryStore:
    """Memória por palavra-chave (TF-IDF simples), sem dependências.

    Serve para desenvolvimento e testes. Não persiste entre reinícios e não
    entende sinônimos. A busca semântica de verdade vem do adaptador Solipsys.
    """

    name = "inmemory"

    def __init__(self) -> None:
        self._chunks: dict[str, list[tuple[ChunkIn, Counter[str]]]] = {}

    def index(self, source_id: str, chunks: list[ChunkIn], tags: list[str] | None = None) -> int:
        self._chunks[source_id] = [(c, Counter(_tokens(c.text))) for c in chunks if c.text.strip()]
        return len(self._chunks[source_id])

    def delete(self, source_id: str) -> None:
        self._chunks.pop(source_id, None)

    def search(
        self, query: str, k: int = 5, source_ids: list[str] | None = None
    ) -> list[SearchHit]:
        q = set(_tokens(query))
        if not q:
            return []
        pool = [
            (sid, chunk, counts)
            for sid, items in self._chunks.items()
            if source_ids is None or sid in source_ids
            for chunk, counts in items
        ]
        n = len(pool) or 1
        df = Counter(t for _, _, counts in pool for t in q if t in counts)
        scored: list[tuple[float, SearchHit]] = []
        for sid, chunk, counts in pool:
            raw = sum((1 + math.log(counts[t])) * math.log(1 + n / df[t]) for t in q if counts[t])
            if raw > 0:
                scored.append(
                    (
                        raw,
                        SearchHit(source_id=sid, text=chunk.text, locator=chunk.locator, score=0.0),
                    )
                )
        scored.sort(key=lambda x: x[0], reverse=True)
        top = scored[:k]
        best = top[0][0] if top else 1.0
        return [hit.model_copy(update={"score": round(raw / best, 4)}) for raw, hit in top]
