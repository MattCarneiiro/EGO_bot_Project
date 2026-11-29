"""Regras de negócio das fontes.

O banco é a fonte da verdade. A memória é derivada: sempre que o
conteúdo de uma fonte muda, os trechos dela são reindexados.
"""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ego.db.models import Source, SourceKind
from ego.memory import MemoryStore
from ego.memory.chunking import chunk_markdown


class SourceNotFound(LookupError):
    pass


class SourceService:
    def __init__(self, db: Session, memory: MemoryStore) -> None:
        self.db = db
        self.memory = memory

    def list(self, kind: SourceKind | None = None) -> list[Source]:
        stmt = select(Source).order_by(Source.updated_at.desc())
        if kind:
            stmt = stmt.where(Source.kind == kind)
        return list(self.db.scalars(stmt))

    def get(self, source_id: str) -> Source:
        src = self.db.get(Source, source_id)
        if not src:
            raise SourceNotFound(source_id)
        return src

    def create_note(self, title: str, content: str = "", tags: list[str] | None = None) -> Source:
        src = Source(kind=SourceKind.note, title=title, content=content, tags=tags or [])
        self.db.add(src)
        self.db.flush()
        self._reindex(src)
        self.db.commit()
        return src

    def update_note(
        self,
        source_id: str,
        *,
        title: str | None = None,
        content: str | None = None,
        tags: list[str] | None = None,
    ) -> Source:
        src = self.get(source_id)
        if src.kind != SourceKind.note:
            raise ValueError("Só notas podem ser editadas.")
        if title is not None:
            src.title = title
        if tags is not None:
            src.tags = tags
        if content is not None and content != src.content:
            src.content = content
            self._reindex(src)
        self.db.commit()
        return src

    def delete(self, source_id: str) -> None:
        src = self.get(source_id)
        self.memory.delete(src.id)
        self.db.delete(src)
        self.db.commit()

    def reindex_all(self) -> int:
        """Reconstrói a memória a partir do banco (usado no boot)."""
        total = 0
        for src in self.db.scalars(select(Source)):
            total += self._reindex(src)
        self.db.commit()
        return total

    def _reindex(self, src: Source) -> int:
        if src.kind == SourceKind.note:
            chunks = chunk_markdown(src.content)
        else:
            chunks = []  # PDFs entram na fase 2.
        n = self.memory.index(src.id, chunks, tags=src.tags)
        src.indexed_at = datetime.now(UTC)
        return n
