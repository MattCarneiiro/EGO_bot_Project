"""Regras de negócio das fontes.

O banco é a fonte da verdade. A memória é derivada: sempre que o
conteúdo de uma fonte muda, os trechos dela são reindexados.
"""

import logging
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ego.db.models import PAGE_BREAK, Source, SourceKind
from ego.ingest.pdf import extract_pdf
from ego.memory import ChunkIn, MemoryStore, SearchHit
from ego.memory.chunking import chunk_markdown, chunk_pages

log = logging.getLogger(__name__)


class SourceNotFound(LookupError):
    pass


class SourceService:
    def __init__(self, db: Session, memory: MemoryStore, files_dir: Path) -> None:
        self.db = db
        self.memory = memory
        self.files_dir = files_dir

    # --- leitura ---------------------------------------------------------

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

    def file_of(self, source_id: str) -> Path:
        src = self.get(source_id)
        if not src.file_path:
            raise SourceNotFound(f"{source_id} não tem arquivo")
        path = self.files_dir / src.file_path
        if not path.is_file():
            raise SourceNotFound(f"arquivo de {source_id} sumiu do disco")
        return path

    def search(self, query: str, k: int = 5) -> list[tuple[SearchHit, str, SourceKind]]:
        """Busca na memória e anexa título/tipo da fonte (sem carregar o conteúdo)."""
        hits = self.memory.search(query, k=k)
        ids = {h.source_id for h in hits}
        rows = self.db.execute(
            select(Source.id, Source.title, Source.kind).where(Source.id.in_(ids))
        ).all()
        info = {r.id: (r.title, r.kind) for r in rows}
        # Fontes apagadas do banco mas ainda no índice são ignoradas.
        return [(h, *info[h.source_id]) for h in hits if h.source_id in info]

    # --- notas -----------------------------------------------------------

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

    # --- PDFs ------------------------------------------------------------

    def create_pdf(self, filename: str, data: bytes, tags: list[str] | None = None) -> Source:
        """Extrai o texto (levanta InvalidPdf se o arquivo for ruim), guarda o
        original em data/files e indexa por página."""
        extracted = extract_pdf(data)
        stem = Path(filename).stem or "documento"
        src = Source(
            kind=SourceKind.pdf,
            title=extracted.title or stem,
            content=PAGE_BREAK.join(extracted.pages),
            tags=tags or [],
            meta={
                "original_filename": filename,
                "page_count": len(extracted.pages),
                "pages_without_text": extracted.pages_without_text,
            },
        )
        self.db.add(src)
        self.db.flush()  # gera o id

        rel = f"{src.id}.pdf"
        self.files_dir.mkdir(parents=True, exist_ok=True)
        (self.files_dir / rel).write_bytes(data)
        src.file_path = rel
        try:
            self._reindex(src)
            self.db.commit()
        except Exception:
            self.db.rollback()
            (self.files_dir / rel).unlink(missing_ok=True)
            self.memory.delete(src.id)
            raise
        return src

    # --- comum -----------------------------------------------------------

    def rename(self, source_id: str, title: str) -> Source:
        src = self.get(source_id)
        src.title = title
        self.db.commit()
        return src

    def delete(self, source_id: str) -> None:
        src = self.get(source_id)
        self.memory.delete(src.id)
        if src.file_path:
            (self.files_dir / src.file_path).unlink(missing_ok=True)
        self.db.delete(src)
        self.db.commit()

    def reindex_all(self) -> int:
        """Reconstrói a memória a partir do banco (usado no boot)."""
        total = 0
        for src in self.db.scalars(select(Source)):
            total += self._reindex(src)
        self.db.commit()
        return total

    def _chunks(self, src: Source) -> list[ChunkIn]:
        match src.kind:
            case SourceKind.note:
                return chunk_markdown(src.content)
            case SourceKind.pdf:
                return chunk_pages(src.pages)
        return []

    def _reindex(self, src: Source) -> int:
        n = self.memory.index(src.id, self._chunks(src), tags=src.tags)
        src.indexed_at = datetime.now(UTC)
        return n
