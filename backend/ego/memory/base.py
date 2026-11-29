"""Contrato da memória semântica.

O EGO entrega trechos de texto já recortados, cada um com um `locator`
(onde ele está na fonte: página, seção, parágrafo...). A memória só
precisa indexar, substituir, apagar e buscar. Ela não sabe se o texto
veio de um PDF ou de uma nota.
"""

from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field


class ChunkIn(BaseModel):
    text: str
    # Ex.: {"page": 4} para PDF, {"section": "Ideias", "paragraph": 2} para nota.
    locator: dict[str, Any] = Field(default_factory=dict)


class SearchHit(BaseModel):
    source_id: str
    text: str
    locator: dict[str, Any] = Field(default_factory=dict)
    # Maior = mais relevante, normalizado em [0, 1].
    score: float
    # Como o trecho foi achado: pelo sentido, pela palavra exata, ou pelos dois.
    matched_by: list[Literal["semantic", "keyword"]] = Field(default_factory=list)


class MemoryStore(Protocol):
    name: str
    # True se o índice sobrevive a reinícios (aí o boot só reindexa o que mudou).
    persistent: bool

    def index(
        self,
        source_id: str,
        chunks: list[ChunkIn],
        tags: list[str] | None = None,
        *,
        context: str | None = None,
        fingerprint: str | None = None,
    ) -> int:
        """Substitui todos os trechos da fonte pelos novos. Retorna quantos foram indexados.

        `context` (ex.: o título) ajuda a busca mas não volta no texto do trecho.
        `fingerprint` identifica a versão indexada (ver `fingerprints`)."""
        ...

    def delete(self, source_id: str) -> None: ...

    def search(
        self,
        query: str,
        k: int = 5,
        source_ids: list[str] | None = None,
        *,
        max_per_source: int | None = None,
    ) -> list[SearchHit]:
        """`max_per_source` limita quantos trechos uma fonte pode ocupar nos resultados."""
        ...

    def fingerprints(self) -> dict[str, str | None]:
        """{source_id: fingerprint} de tudo o que está indexado."""
        ...
