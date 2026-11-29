"""Modelos persistidos.

Tudo que o EGO conhece é uma `Source`. O `kind` diz de onde o texto vem
(pdf, note, e no futuro web, youtube...), mas o resto do sistema
(indexação, busca, citações, âncoras) trata todas do mesmo jeito.
"""

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Enum, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ego.db.session import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(UTC)


class SourceKind(enum.StrEnum):
    pdf = "pdf"
    note = "note"


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    kind: Mapped[SourceKind] = mapped_column(Enum(SourceKind, native_enum=False))
    title: Mapped[str] = mapped_column(String(300))
    # Notas: markdown editável. PDFs: texto extraído (somente leitura).
    content: Mapped[str] = mapped_column(Text, default="")
    # Caminho do arquivo original dentro de data/files (só para fontes com arquivo).
    file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
