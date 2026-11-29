import json
from collections.abc import Iterator

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse

from ego.api.deps import ContainerDep, ConversationServiceDep, make_conversation_service
from ego.api.schemas import (
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    ConversationRename,
    MessageCreate,
)
from ego.services.conversations import ConversationNotFound

router = APIRouter(prefix="/api/conversations", tags=["chat"])


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Conversa não encontrada")


@router.get("", response_model=list[ConversationOut])
def list_conversations(svc: ConversationServiceDep):
    return svc.list()


@router.post("", response_model=ConversationOut, status_code=201)
def create_conversation(body: ConversationCreate, svc: ConversationServiceDep):
    return svc.create(body.title)


@router.get("/{conv_id}", response_model=ConversationDetail)
def get_conversation(conv_id: str, svc: ConversationServiceDep):
    try:
        return svc.get(conv_id)
    except ConversationNotFound:
        raise _not_found() from None


@router.patch("/{conv_id}", response_model=ConversationOut)
def rename_conversation(conv_id: str, body: ConversationRename, svc: ConversationServiceDep):
    try:
        return svc.rename(conv_id, body.title)
    except ConversationNotFound:
        raise _not_found() from None


@router.delete("/{conv_id}", status_code=204)
def delete_conversation(conv_id: str, svc: ConversationServiceDep) -> None:
    try:
        svc.delete(conv_id)
    except ConversationNotFound:
        raise _not_found() from None


@router.post(
    "/{conv_id}/messages",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
def send_message(conv_id: str, body: MessageCreate, c: ContainerDep, svc: ConversationServiceDep):
    """Envia uma mensagem e devolve um stream SSE de eventos:
    `user_message`, `status` (0+), e por fim `assistant_message` ou `error`."""
    try:
        svc.get(conv_id)  # 404 antes de abrir o stream
    except ConversationNotFound:
        raise _not_found() from None

    def events() -> Iterator[str]:
        # Sessão própria: o stream continua depois que as dependências da rota terminam.
        with c.sessions() as db:
            stream_svc = make_conversation_service(c, db)
            for ev in stream_svc.send(conv_id, body.content, body.active_source_id):
                yield f"event: {ev['type']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
