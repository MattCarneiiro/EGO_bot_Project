"""Modelos persistidos.

Tudo que o EGO conhece é uma `Source`. O `kind` diz de onde o texto vem
(pdf, note, e no futuro web, youtube...), mas o resto do sistema
(indexação, busca, citações, âncoras) trata todas do mesmo jeito.
"""

import enum
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Enum, String, Text, TypeDecorator
from sqlalchemy.orm import Mapped, mapped_column

from ego.db.session import Base

# Separa páginas no `content` de fontes paginadas (PDF).
PAGE_BREAK = "\f"


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """SQLite não guarda fuso: grava em UTC e devolve com tzinfo=UTC."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is not None and value.tzinfo is not None:
            value = value.astimezone(UTC).replace(tzinfo=None)
        return value

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        return value.replace(tzinfo=UTC) if value is not None else None


class SourceKind(enum.StrEnum):
    pdf = "pdf"
    note = "note"


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    kind: Mapped[SourceKind] = mapped_column(Enum(SourceKind, native_enum=False))
    title: Mapped[str] = mapped_column(String(300))
    # Notas: markdown editável. PDFs: texto extraído, páginas separadas por PAGE_BREAK.
    content: Mapped[str] = mapped_column(Text, default="")
    # Caminho do arquivo original, relativo a data/files (só para fontes com arquivo).
    file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Dados específicos do tipo. PDF: {"page_count", "pages_without_text", "original_filename"}.
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, onupdate=_now)
    indexed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    @property
    def pages(self) -> list[str]:
        return self.content.split(PAGE_BREAK) if self.content else []
