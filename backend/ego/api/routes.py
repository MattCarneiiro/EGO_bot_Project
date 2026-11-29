from fastapi import APIRouter, HTTPException, Query, status

from ego import __version__
from ego.api.deps import ContainerDep, SourceServiceDep
from ego.api.schemas import (
    HealthOut,
    NoteCreate,
    NoteUpdate,
    SearchHitOut,
    SourceDetail,
    SourceSummary,
)
from ego.db.models import SourceKind
from ego.services.sources import SourceNotFound

router = APIRouter(prefix="/api")


@router.get("/health", response_model=HealthOut, tags=["system"])
def health(c: ContainerDep) -> HealthOut:
    return HealthOut(
        status="ok",
        version=__version__,
        llm_provider=c.llm.name,
        llm_model=c.llm.model,
        memory_backend=c.memory.name,
    )


@router.get("/sources", response_model=list[SourceSummary], tags=["sources"])
def list_sources(svc: SourceServiceDep, kind: SourceKind | None = None):
    return svc.list(kind)


@router.get("/sources/{source_id}", response_model=SourceDetail, tags=["sources"])
def get_source(source_id: str, svc: SourceServiceDep):
    try:
        return svc.get(source_id)
    except SourceNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fonte não encontrada") from None


@router.delete("/sources/{source_id}", status_code=204, tags=["sources"])
def delete_source(source_id: str, svc: SourceServiceDep) -> None:
    try:
        svc.delete(source_id)
    except SourceNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fonte não encontrada") from None


@router.post("/notes", response_model=SourceDetail, status_code=201, tags=["notes"])
def create_note(body: NoteCreate, svc: SourceServiceDep):
    return svc.create_note(body.title, body.content, body.tags)


@router.patch("/notes/{source_id}", response_model=SourceDetail, tags=["notes"])
def update_note(source_id: str, body: NoteUpdate, svc: SourceServiceDep):
    try:
        return svc.update_note(source_id, title=body.title, content=body.content, tags=body.tags)
    except SourceNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nota não encontrada") from None
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from None


@router.get("/search", response_model=list[SearchHitOut], tags=["search"])
def search(
    c: ContainerDep,
    svc: SourceServiceDep,
    q: str = Query(min_length=1),
    k: int = Query(default=5, ge=1, le=50),
):
    hits = c.memory.search(q, k=k)
    titles = {s.id: s for s in svc.list()}
    return [
        SearchHitOut(
            source_id=h.source_id,
            source_title=titles[h.source_id].title,
            source_kind=titles[h.source_id].kind,
            text=h.text,
            locator=h.locator,
            score=h.score,
        )
        for h in hits
        if h.source_id in titles
    ]
