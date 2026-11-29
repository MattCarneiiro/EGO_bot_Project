from fastapi import APIRouter, HTTPException, Query, status

from ego.api.deps import AnnotationServiceDep
from ego.api.schemas import (
    AnnotationCreate,
    AnnotationOut,
    AnnotationUpdate,
    AnnotationWithSource,
    SourceDetail,
)
from ego.services.annotations import AnnotationNotFound
from ego.services.sources import SourceNotFound

router = APIRouter(prefix="/api", tags=["annotations"])


def _http(e: Exception) -> HTTPException:
    if isinstance(e, SourceNotFound):
        return HTTPException(status.HTTP_404_NOT_FOUND, "Fonte não encontrada")
    if isinstance(e, AnnotationNotFound):
        return HTTPException(status.HTTP_404_NOT_FOUND, "Anotação não encontrada")
    return HTTPException(status.HTTP_400_BAD_REQUEST, str(e))


@router.get("/sources/{source_id}/annotations", response_model=list[AnnotationOut])
def list_source_annotations(source_id: str, svc: AnnotationServiceDep):
    try:
        return svc.list_for(source_id)
    except SourceNotFound as e:
        raise _http(e) from None


@router.post("/sources/{source_id}/annotations", response_model=AnnotationOut, status_code=201)
def create_annotation(source_id: str, body: AnnotationCreate, svc: AnnotationServiceDep):
    try:
        return svc.create(
            source_id, quote=body.quote, page=body.page, comment=body.comment, color=body.color
        )
    except (SourceNotFound, ValueError) as e:
        raise _http(e) from None


@router.post(
    "/sources/{source_id}/annotations/export", response_model=SourceDetail, status_code=201
)
def export_annotations(source_id: str, svc: AnnotationServiceDep):
    """Cria uma nota com todas as anotações da fonte."""
    try:
        return svc.export_note(source_id)
    except (SourceNotFound, ValueError) as e:
        raise _http(e) from None


@router.get("/annotations", response_model=list[AnnotationWithSource])
def list_annotations(svc: AnnotationServiceDep, limit: int = Query(200, ge=1, le=1000)):
    return [
        AnnotationWithSource.model_validate(a, from_attributes=True).model_copy(
            update={"source_title": title}
        )
        for a, title in svc.list_all(limit)
    ]


@router.patch("/annotations/{annotation_id}", response_model=AnnotationOut)
def update_annotation(annotation_id: str, body: AnnotationUpdate, svc: AnnotationServiceDep):
    try:
        return svc.update(annotation_id, comment=body.comment, color=body.color)
    except AnnotationNotFound as e:
        raise _http(e) from None


@router.delete("/annotations/{annotation_id}", status_code=204)
def delete_annotation(annotation_id: str, svc: AnnotationServiceDep) -> None:
    try:
        svc.delete(annotation_id)
    except AnnotationNotFound as e:
        raise _http(e) from None
