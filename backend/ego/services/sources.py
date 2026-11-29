"""Regras de negócio das fontes.

O banco é a fonte da verdade. A memória é derivada: sempre que o
conteúdo de uma fonte muda, os trechos dela são reindexados.
"""

import hashlib
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from ego.db.models import PAGE_BREAK, Annotation, Source, SourceKind, SourceOrigin, origin_of
from ego.ingest.pdf import extract_pdf
from ego.memory import ChunkIn, MemoryStore, SearchHit
from ego.memory.chunking import CHUNKER_VERSION, chunk_markdown, chunk_pages

log = logging.getLogger(__name__)

# As anotações de uma fonte ficam na memória como uma "pseudo-fonte" à parte:
# anotar reindexa só a lista de anotações, não o PDF inteiro.
ANNOTATIONS_SUFFIX = "#ann"
# Anotações são o que o Criador marcou como importante: sobem um pouco no ranking.
ANNOTATION_BOOST = 1.15


def annotations_memory_id(source_id: str) -> str:
    return source_id + ANNOTATIONS_SUFFIX


def owner_of(memory_id: str) -> str:
    """Id da fonte dona de um id de memória (a própria fonte ou suas anotações)."""
    return memory_id.removesuffix(ANNOTATIONS_SUFFIX)


class Found(NamedTuple):
    """Um resultado de busca com o que a interface e a IA precisam saber da fonte."""

    hit: SearchHit
    title: str
    kind: SourceKind
    origin: SourceOrigin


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

    def search(self, query: str, k: int = 5, max_per_source: int | None = None) -> list[Found]:
        """Busca na memória e anexa título, tipo e origem da fonte (sem carregar o conteúdo).

        Ordem: anotações do Criador, PDFs e notas dele vêm antes de qualquer nota
        derivada (gerada pelo EGO ou montada a partir de anotações), que só aparece
        depois. Dentro de cada grupo, vale a relevância; anotações levam um bônus.

        Trechos de anotações voltam com o id da fonte dona e `annotation_id`
        no locator. `max_per_source` vale para a fonte dona: PDF e anotações
        dele somam juntos."""
        # Pede a mais: o limite por fonte e a prioridade são aplicados depois.
        raw = self.memory.search(query, k=k * 3, max_per_source=max_per_source)
        merged = [
            h.model_copy(
                update={
                    "source_id": owner_of(h.source_id),
                    "score": min(1.0, round(h.score * ANNOTATION_BOOST, 4)),
                }
            )
            if h.source_id.endswith(ANNOTATIONS_SUFFIX)
            else h
            for h in raw
        ]
        ids = {h.source_id for h in merged}
        rows = self.db.execute(
            select(Source.id, Source.title, Source.kind, Source.meta).where(Source.id.in_(ids))
        ).all()
        info = {r.id: (r.title, r.kind, origin_of(r.meta)) for r in rows}
        # Fontes apagadas do banco mas ainda no índice são ignoradas.
        merged = [h for h in merged if h.source_id in info]
        merged.sort(key=lambda h: (info[h.source_id][2].derived, -h.score))

        found: list[Found] = []
        per_source: dict[str, int] = {}
        for h in merged:
            if max_per_source and per_source.get(h.source_id, 0) >= max_per_source:
                continue
            per_source[h.source_id] = per_source.get(h.source_id, 0) + 1
            found.append(Found(h, *info[h.source_id]))
            if len(found) == k:
                break
        return found

    # --- notas -----------------------------------------------------------

    def create_note(
        self,
        title: str,
        content: str = "",
        tags: list[str] | None = None,
        origin: SourceOrigin = SourceOrigin.user,
    ) -> Source:
        src = Source(
            kind=SourceKind.note,
            title=title,
            content=content,
            tags=tags or [],
            meta={"origin": origin.value},
        )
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
        changed = False
        if title is not None and title != src.title:
            src.title, changed = title, True
        if tags is not None and tags != src.tags:
            src.tags, changed = tags, True
        if content is not None and content != src.content:
            src.content, changed = content, True
        if changed:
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
        if title != src.title:
            src.title = title
            # O título entra na busca como contexto, inclusive das anotações.
            self._reindex(src)
            self.reindex_annotations(src)
        self.db.commit()
        return src

    def set_origin(self, source_id: str, origin: SourceOrigin) -> Source:
        """Marca uma nota como do Criador ou derivada. Só muda a prioridade na busca."""
        src = self.get(source_id)
        if src.kind != SourceKind.note:
            raise ValueError("Só notas têm origem ajustável; PDFs são sempre fontes originais.")
        src.meta = {**src.meta, "origin": origin.value}  # novo dict: o SQLAlchemy detecta
        self.db.commit()
        return src

    def delete(self, source_id: str) -> None:
        src = self.get(source_id)
        self.memory.delete(src.id)
        self.memory.delete(annotations_memory_id(src.id))
        if src.file_path:
            (self.files_dir / src.file_path).unlink(missing_ok=True)
        self.db.delete(src)
        self.db.commit()

    def sync_memory(self) -> tuple[int, int]:
        """Deixa a memória igual ao banco (usado no boot).

        Reindexa só as fontes cujo fingerprint mudou (ou todas, se a memória não
        persiste ou trocou de modelo) e remove do índice o que não existe mais.
        Retorna (fontes reindexadas, fontes removidas do índice).
        """
        indexed = self.memory.fingerprints()
        reindexed = 0
        seen: set[str] = set()
        for src in self.db.scalars(select(Source)):
            seen.add(src.id)
            if indexed.get(src.id) != self.fingerprint(src):
                log.info("Indexando “%s”", src.title)
                self._reindex(src)
                reindexed += 1
            if src.annotations:
                ann_id = annotations_memory_id(src.id)
                seen.add(ann_id)
                if indexed.get(ann_id) != self.annotations_fingerprint(src):
                    self.reindex_annotations(src)
        orphans = set(indexed) - seen
        for sid in orphans:
            self.memory.delete(sid)
        self.db.commit()
        return reindexed, len(orphans)

    @staticmethod
    def fingerprint(src: Source) -> str:
        """Muda sempre que o que vai para a memória mudaria."""
        raw = f"{CHUNKER_VERSION}|{src.kind}|{src.title}|{','.join(src.tags)}|{src.content}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def annotations_fingerprint(src: Source) -> str:
        parts = [CHUNKER_VERSION, src.title] + [
            f"{a.id}|{a.page}|{a.quote}|{a.comment}" for a in src.annotations
        ]
        return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()

    def reindex_annotations(self, src: Source) -> int:
        """Reindexa as anotações da fonte (ou remove do índice, se não houver)."""
        mem_id = annotations_memory_id(src.id)
        if not src.annotations:
            self.memory.delete(mem_id)
            return 0
        chunks = [
            ChunkIn(text=annotation_text(a.quote, a.comment), locator=annotation_locator(a))
            for a in src.annotations
        ]
        return self.memory.index(
            mem_id,
            chunks,
            tags=src.tags,
            context=f"Anotação do Criador em {src.title}",
            fingerprint=self.annotations_fingerprint(src),
        )

    def _chunks(self, src: Source) -> list[ChunkIn]:
        match src.kind:
            case SourceKind.note:
                return chunk_markdown(src.content)
            case SourceKind.pdf:
                return chunk_pages(src.pages)
        return []

    def _reindex(self, src: Source) -> int:
        n = self.memory.index(
            src.id,
            self._chunks(src),
            tags=src.tags,
            context=src.title,
            fingerprint=self.fingerprint(src),
        )
        src.indexed_at = datetime.now(UTC)
        return n


def annotation_text(quote: str, comment: str) -> str:
    """Como uma anotação aparece para a busca e para a IA."""
    quote_line = f"“{quote}”"
    return f"{comment.strip()}\n\n{quote_line}" if comment.strip() else quote_line


def annotation_locator(a: Annotation) -> dict:
    loc: dict = {"annotation_id": a.id}
    if a.page:
        loc["page"] = a.page
    return loc
