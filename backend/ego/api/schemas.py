from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ego.chat.citations import Citation
from ego.db.models import AnnotationColor, ProposalStatus, SourceKind, SourceOrigin


class HealthOut(BaseModel):
    status: str
    version: str
    llm_provider: str
    llm_model: str
    memory_backend: str


class SourceSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: SourceKind
    title: str
    tags: list[str]
    meta: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    indexed_at: datetime | None


class SourceDetail(SourceSummary):
    content: str


class NoteCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    content: str = ""
    tags: list[str] = Field(default_factory=list)


class NoteUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    content: str | None = None
    tags: list[str] | None = None


class SourceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    # Só para notas: "user" (minha) ou "ego"/"annotations" (derivada, prioridade menor).
    origin: SourceOrigin | None = None


class SearchHitOut(BaseModel):
    source_id: str
    source_title: str
    source_kind: SourceKind
    source_origin: SourceOrigin
    text: str
    locator: dict[str, Any]
    score: float
    matched_by: list[Literal["semantic", "keyword"]]


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=300)


class ConversationRename(BaseModel):
    title: str = Field(min_length=1, max_length=300)


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: Literal["user", "assistant"]
    content: str
    citations: list[Citation]
    created_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=20_000)
    # Fonte aberta na tela, para o EGO entender "isso", "este PDF".
    active_source_id: str | None = None


class AnnotationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_id: str
    page: int | None
    quote: str
    comment: str
    color: AnnotationColor
    created_at: datetime
    updated_at: datetime


class AnnotationWithSource(AnnotationOut):
    source_title: str = ""


class AnnotationCreate(BaseModel):
    quote: str = Field(min_length=1)
    page: int | None = None
    comment: str = ""
    color: AnnotationColor = AnnotationColor.yellow


class AnnotationUpdate(BaseModel):
    comment: str | None = None
    color: AnnotationColor | None = None


class ProposalOut(BaseModel):
    id: str
    source_id: str
    # Vazio = a proposta troca a nota inteira.
    original_snippet: str | None
    new_text: str
    justification: str
    status: ProposalStatus
    created_at: datetime
    current_content: str
    # Como a nota fica se aceitar. None = não dá mais para aplicar (ver `problem`).
    proposed_content: str | None
    problem: str | None
