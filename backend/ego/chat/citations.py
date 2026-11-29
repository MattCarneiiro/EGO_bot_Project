"""Citações numeradas de uma resposta.

Todo trecho que chega ao modelo (busca inicial, ferramentas) ganha um
número [n]. O modelo cita esses números e, no fim, só as citações
realmente usadas na resposta são guardadas e mostradas.
"""

import json
import re
from typing import Any

from pydantic import BaseModel

from ego.db.models import SourceKind

_REF = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
PREVIEW_CHARS = 400


class Citation(BaseModel):
    n: int
    source_id: str
    source_title: str
    source_kind: SourceKind
    locator: dict[str, Any]
    text: str


class CitationRegistry:
    def __init__(self) -> None:
        self.items: list[Citation] = []
        self._by_key: dict[str, int] = {}

    def add(
        self,
        *,
        source_id: str,
        source_title: str,
        source_kind: SourceKind,
        locator: dict[str, Any],
        text: str,
    ) -> int:
        """Registra um trecho e devolve o número dele (o mesmo trecho reaproveita o número)."""
        key = f"{source_id}|{json.dumps(locator, sort_keys=True)}|{text[:120]}"
        if key in self._by_key:
            return self._by_key[key]
        n = len(self.items) + 1
        self.items.append(
            Citation(
                n=n,
                source_id=source_id,
                source_title=source_title,
                source_kind=source_kind,
                locator=locator,
                text=text[:PREVIEW_CHARS],
            )
        )
        self._by_key[key] = n
        return n

    def used_in(self, answer: str) -> list[Citation]:
        refs: set[int] = set()
        for m in _REF.finditer(answer):
            refs.update(int(x) for x in m.group(1).split(","))
        return [c for c in self.items if c.n in refs]


def format_locator(locator: dict[str, Any]) -> str:
    if page := locator.get("page"):
        return f"pág. {page}"
    parts = []
    if section := locator.get("section"):
        parts.append(f"seção “{section}”")
    if par := locator.get("paragraph"):
        parts.append(f"§{par}")
    return ", ".join(parts) or "documento inteiro"


def describe_passage(kind: SourceKind, locator: dict[str, Any]) -> str:
    """Rótulo de um trecho para a IA: tipo da fonte + onde está.

    Deixa claro o que é fonte original (PDF) e o que é nota (muitas vezes um
    resumo feito a partir das fontes), e o que é anotação do Criador.
    """
    if locator.get("annotation_id"):
        label = "anotação do Criador"
    elif kind == SourceKind.pdf:
        label = "PDF, fonte original"
    else:
        label = "nota"
    return f"{label}, {format_locator(locator)}"
