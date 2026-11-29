from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse

from ego import __version__
from ego.api.deps import ContainerDep, SourceServiceDep
from ego.api.schemas import (
    HealthOut,
    NoteCreate,
    NoteUpdate,
    SearchHitOut,
    SourceDetail,
    SourceSummary,
    SourceUpdate,
)
from ego.db.models import SourceKind
from ego.ingest.pdf import InvalidPdf
from ego.services.sources import SourceNotFound

MAX_UPLOAD_BYTES = 200 * 1024 * 1024


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Fonte não encontrada")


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
        raise _not_found() from None


@router.patch("/sources/{source_id}", response_model=SourceDetail, tags=["sources"])
def update_source(source_id: str, body: SourceUpdate, svc: SourceServiceDep):
    """Renomeia a fonte e/ou muda a origem de uma nota (minha ou gerada)."""
    try:
        src = svc.get(source_id)
        if body.title is not None:
            src = svc.rename(source_id, body.title)
        if body.origin is not None:
            src = svc.set_origin(source_id, body.origin)
        return src
    except SourceNotFound:
        raise _not_found() from None
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from None


@router.get(
    "/sources/{source_id}/file",
    response_class=FileResponse,
    tags=["sources"],
    responses={200: {"content": {"application/pdf": {}}}},
)
def get_source_file(source_id: str, svc: SourceServiceDep):
    try:
        path = svc.file_of(source_id)
    except SourceNotFound:
        raise _not_found() from None
    return FileResponse(path, media_type="application/pdf")


@router.post("/sources/pdf", response_model=SourceDetail, status_code=201, tags=["sources"])
def upload_pdf(svc: SourceServiceDep, file: Annotated[UploadFile, File()]):
    # Rota síncrona: extração e indexação rodam no threadpool, sem travar o servidor.
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "PDF maior que 200 MB")
    if not data.startswith(b"%PDF"):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Envie um arquivo PDF")
    try:
        return svc.create_pdf(file.filename or "documento.pdf", data)
    except InvalidPdf as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from None


@router.delete("/sources/{source_id}", status_code=204, tags=["sources"])
def delete_source(source_id: str, svc: SourceServiceDep) -> None:
    try:
        svc.delete(source_id)
    except SourceNotFound:
        raise _not_found() from None


@router.post("/notes", response_model=SourceDetail, status_code=201, tags=["notes"])
def create_note(body: NoteCreate, svc: SourceServiceDep):
    return svc.create_note(body.title, body.content, body.tags)


@router.patch("/notes/{source_id}", response_model=SourceDetail, tags=["notes"])
def update_note(source_id: str, body: NoteUpdate, svc: SourceServiceDep):
    try:
        return svc.update_note(source_id, title=body.title, content=body.content, tags=body.tags)
    except SourceNotFound:
        raise _not_found() from None
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from None


@router.get("/search", response_model=list[SearchHitOut], tags=["search"])
def search(
    svc: SourceServiceDep,
    q: str = Query(min_length=1),
    k: int = Query(default=5, ge=1, le=50),
    per_source: int | None = Query(
        default=None, ge=1, description="Máx. de trechos por fonte (mais variedade)."
    ),
):
    return [
        SearchHitOut(
            source_id=f.hit.source_id,
            source_title=f.title,
            source_kind=f.kind,
            source_origin=f.origin,
            text=f.hit.text,
            locator=f.hit.locator,
            score=f.hit.score,
            matched_by=f.hit.matched_by,
        )
        for f in svc.search(q, k, max_per_source=per_source)
    ]
