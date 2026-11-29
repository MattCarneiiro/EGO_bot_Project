from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ego.db.models import SourceKind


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


class SourceRename(BaseModel):
    title: str = Field(min_length=1, max_length=300)


class SearchHitOut(BaseModel):
    source_id: str
    source_title: str
    source_kind: SourceKind
    text: str
    locator: dict[str, Any]
    score: float
