"""Modelos persistidos.

Tudo que o EGO conhece é uma `Source`. O `kind` diz de onde o texto vem
(pdf, note, e no futuro web, youtube...), mas o resto do sistema
(indexação, busca, citações, âncoras) trata todas do mesmo jeito.
"""

import enum
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Integer, String, Text, TypeDecorator
from sqlalchemy.orm import Mapped, mapped_column, relationship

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


class SourceOrigin(enum.StrEnum):
    """Quem produziu o conteúdo. Fica em `Source.meta["origin"]`.

    Notas derivadas (geradas pelo EGO ou montadas a partir das anotações) aparecem
    na busca, mas sempre depois das anotações, dos PDFs e das notas do Criador.
    """

    user = "user"  # escrito pelo Criador (e todo PDF)
    ego = "ego"  # criado pela IA (criar_nota)
    annotations = "annotations"  # "Virar nota": cópia das anotações de uma fonte

    @property
    def derived(self) -> bool:
        return self != SourceOrigin.user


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

    annotations: Mapped[list["Annotation"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
        order_by="(Annotation.page, Annotation.created_at)",
    )

    @property
    def pages(self) -> list[str]:
        return self.content.split(PAGE_BREAK) if self.content else []

    @property
    def origin(self) -> SourceOrigin:
        return origin_of(self.meta)


def origin_of(meta: dict[str, Any] | None) -> SourceOrigin:
    try:
        return SourceOrigin((meta or {}).get("origin", "user"))
    except ValueError:
        return SourceOrigin.user


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(String(300), default="Nova conversa")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, onupdate=_now)

    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessage.seq",
    )


class ChatMessage(Base):
    """Mensagem final de uma conversa. O vai-e-vem de ferramentas não é guardado;
    só o texto e as citações que a resposta realmente usou."""

    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    seq: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(16))  # "user" | "assistant"
    content: Mapped[str] = mapped_column(Text, default="")
    # Lista de Citation (ver ego.chat.citations), só em respostas do assistente.
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class AnnotationColor(enum.StrEnum):
    yellow = "yellow"
    green = "green"
    blue = "blue"
    pink = "pink"


class Annotation(Base):
    """Trecho que o Criador destacou numa fonte, com comentário opcional.

    O destaque é reencontrado na página pelo próprio texto (`quote`), sem
    coordenadas: continua funcionando se o zoom ou o tamanho da tela mudar.
    """

    __tablename__ = "annotations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quote: Mapped[str] = mapped_column(Text)
    comment: Mapped[str] = mapped_column(Text, default="")
    color: Mapped[AnnotationColor] = mapped_column(
        Enum(AnnotationColor, native_enum=False), default=AnnotationColor.yellow
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, onupdate=_now)

    source: Mapped[Source] = relationship(back_populates="annotations")


class ProposalStatus(enum.StrEnum):
    pending = "pending"
    accepted = "accepted"
    rejected = "rejected"


class EditProposal(Base):
    """Edição que o EGO propõe numa nota. Nada muda até o Criador aceitar.

    Dois modos:
    - trecho (`original_snippet` preenchido): troca um trecho exato por `new_text`;
      continua aplicável mesmo se o resto da nota mudar.
    - nota inteira (`original_snippet` vazio): troca todo o conteúdo; só é
      aplicável se a nota ainda estiver como em `base_content`.
    """

    __tablename__ = "edit_proposals"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    original_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_text: Mapped[str] = mapped_column(Text)
    base_content: Mapped[str] = mapped_column(Text, default="")
    justification: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[ProposalStatus] = mapped_column(
        Enum(ProposalStatus, native_enum=False), default=ProposalStatus.pending
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    source: Mapped[Source] = relationship()
