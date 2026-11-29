import math
import re
import unicodedata
from collections import Counter, defaultdict

from ego.memory.base import ChunkIn, SearchHit


def _tokens(text: str) -> list[str]:
    norm = unicodedata.normalize("NFKD", text.lower())
    norm = "".join(c for c in norm if not unicodedata.combining(c))
    return [t for t in re.findall(r"\w+", norm) if len(t) > 2]


class InMemoryStore:
    """Memória por palavra-chave (TF-IDF simples), sem dependências.

    Serve para testes e para rodar sem baixar modelo. Não persiste entre
    reinícios e não entende sinônimos: a busca por sentido vem do Solipsys.
    """

    name = "inmemory"
    persistent = False

    def __init__(self) -> None:
        self._chunks: dict[str, list[tuple[ChunkIn, Counter[str]]]] = {}
        self._fingerprints: dict[str, str | None] = {}

    def index(
        self,
        source_id: str,
        chunks: list[ChunkIn],
        tags: list[str] | None = None,
        *,
        context: str | None = None,
        fingerprint: str | None = None,
    ) -> int:
        ctx = Counter(_tokens(context or ""))
        self._chunks[source_id] = [
            (c, Counter(_tokens(c.text)) + ctx) for c in chunks if c.text.strip()
        ]
        self._fingerprints[source_id] = fingerprint
        return len(self._chunks[source_id])

    def delete(self, source_id: str) -> None:
        self._chunks.pop(source_id, None)
        self._fingerprints.pop(source_id, None)

    def fingerprints(self) -> dict[str, str | None]:
        return dict(self._fingerprints)

    def search(
        self,
        query: str,
        k: int = 5,
        source_ids: list[str] | None = None,
        *,
        max_per_source: int | None = None,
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
                hit = SearchHit(
                    source_id=sid,
                    text=chunk.text,
                    locator=chunk.locator,
                    score=0.0,
                    matched_by=["keyword"],
                )
                scored.append((raw, hit))
        scored.sort(key=lambda x: x[0], reverse=True)

        top: list[tuple[float, SearchHit]] = []
        per_source: dict[str, int] = defaultdict(int)
        for raw, hit in scored:
            if max_per_source and per_source[hit.source_id] >= max_per_source:
                continue
            per_source[hit.source_id] += 1
            top.append((raw, hit))
            if len(top) == k:
                break
        best = top[0][0] if top else 1.0
        return [hit.model_copy(update={"score": round(raw / best, 4)}) for raw, hit in top]
