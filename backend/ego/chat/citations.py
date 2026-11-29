"""Citações numeradas de uma resposta.

Todo trecho que chega ao modelo (busca inicial, ferramentas) ganha um
número [n]. O modelo cita esses números e, no fim, só as citações
realmente usadas na resposta são guardadas e mostradas.
"""

import json
import re
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from ego.db.models import SourceKind, SourceOrigin

if TYPE_CHECKING:
    from ego.services.sources import Found

_REF = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
PREVIEW_CHARS = 400


class Citation(BaseModel):
    n: int
    source_id: str
    source_title: str
    source_kind: SourceKind
    # Citações antigas (antes da origem existir) são tratadas como do Criador.
    source_origin: SourceOrigin = SourceOrigin.user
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
        source_origin: SourceOrigin = SourceOrigin.user,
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
                source_origin=source_origin,
                locator=locator,
                text=text[:PREVIEW_CHARS],
            )
        )
        self._by_key[key] = n
        return n

    def prefer_originals(self, answer: str) -> str:
        """Num grupo como [1, 2, 5], se já há uma fonte original (anotação, PDF ou nota
        do Criador), tira as notas derivadas: a afirmação já está bem sustentada.
        Uma nota derivada citada sozinha continua, porque é a única base daquilo."""
        derived = {c.n for c in self.items if c.source_origin.derived}
        if not derived:
            return answer

        def fix(m: re.Match[str]) -> str:
            nums = [int(x) for x in m.group(1).split(",")]
            originals = [n for n in nums if n not in derived]
            kept = originals if originals else nums
            return "[" + ", ".join(str(n) for n in kept) + "]"

        return _REF.sub(fix, answer)

    def used_in(self, answer: str) -> list[Citation]:
        refs: set[int] = set()
        for m in _REF.finditer(answer):
            refs.update(int(x) for x in m.group(1).split(","))
        return [c for c in self.items if c.n in refs]

    def add_found(self, found: Iterable["Found"]) -> list[str]:
        """Registra resultados de busca e devolve as linhas numeradas para o modelo."""
        lines = []
        for f in found:
            n = self.add(
                source_id=f.hit.source_id,
                source_title=f.title,
                source_kind=f.kind,
                source_origin=f.origin,
                locator=f.hit.locator,
                text=f.hit.text,
            )
            label = describe_passage(f.kind, f.hit.locator, f.origin)
            lines.append(f"[{n}] {f.title} ({label}): {f.hit.text}")
        return lines


def format_locator(locator: dict[str, Any]) -> str:
    if page := locator.get("page"):
        return f"pág. {page}"
    parts = []
    if section := locator.get("section"):
        parts.append(f"seção “{section}”")
    if par := locator.get("paragraph"):
        parts.append(f"§{par}")
    return ", ".join(parts) or "documento inteiro"


def describe_passage(
    kind: SourceKind, locator: dict[str, Any], origin: SourceOrigin = SourceOrigin.user
) -> str:
    """Rótulo de um trecho para a IA: de onde vem e onde está.

    A ordem de confiança é: anotação do Criador e PDF (fontes originais), nota do
    Criador, e por último notas derivadas (geradas pelo EGO ou cópias de anotações).
    """
    if locator.get("annotation_id"):
        label = "anotação do Criador"
    elif kind == SourceKind.pdf:
        label = "PDF, fonte original"
    elif origin == SourceOrigin.ego:
        label = "nota gerada pelo EGO, resumo secundário"
    elif origin == SourceOrigin.annotations:
        label = "nota com cópia das anotações, secundária"
    else:
        label = "nota do Criador"
    return f"{label}, {format_locator(locator)}"
