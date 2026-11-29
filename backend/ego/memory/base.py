"""Contrato da memória semântica.

O EGO entrega trechos de texto já recortados, cada um com um `locator`
(onde ele está na fonte: página, seção, parágrafo...). A memória só
precisa indexar, substituir, apagar e buscar. Ela não sabe se o texto
veio de um PDF ou de uma nota.
"""

from typing import Any, Protocol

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


class MemoryStore(Protocol):
    name: str

    def index(self, source_id: str, chunks: list[ChunkIn], tags: list[str] | None = None) -> int:
        """Substitui todos os trechos da fonte pelos novos. Retorna quantos foram indexados."""
        ...

    def delete(self, source_id: str) -> None: ...

    def search(
        self, query: str, k: int = 5, source_ids: list[str] | None = None
    ) -> list[SearchHit]: ...
