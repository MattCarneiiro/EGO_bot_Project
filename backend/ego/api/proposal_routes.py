from fastapi import APIRouter, HTTPException, status

from ego.api.deps import ProposalServiceDep
from ego.api.schemas import ProposalOut, SourceDetail
from ego.services.proposals import ProposalConflict, ProposalNotFound, ProposalPreview
from ego.services.sources import SourceNotFound

router = APIRouter(prefix="/api", tags=["writing"])


def _out(p: ProposalPreview) -> ProposalOut:
    return ProposalOut(
        id=p.proposal.id,
        source_id=p.proposal.source_id,
        original_snippet=p.proposal.original_snippet,
        new_text=p.proposal.new_text,
        justification=p.proposal.justification,
        status=p.proposal.status,
        created_at=p.proposal.created_at,
        current_content=p.current_content,
        proposed_content=p.proposed_content,
        problem=p.problem,
    )


@router.get("/notes/{note_id}/proposals", response_model=list[ProposalOut])
def list_proposals(note_id: str, svc: ProposalServiceDep):
    """Propostas pendentes, já com o conteúdo resultante para o diff."""
    try:
        return [_out(p) for p in svc.pending_for(note_id)]
    except SourceNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nota não encontrada") from None
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from None


@router.post("/proposals/{proposal_id}/accept", response_model=SourceDetail)
def accept_proposal(proposal_id: str, svc: ProposalServiceDep):
    try:
        return svc.accept(proposal_id)
    except ProposalNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Proposta não encontrada") from None
    except ProposalConflict as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from None


@router.post("/proposals/{proposal_id}/reject", status_code=204)
def reject_proposal(proposal_id: str, svc: ProposalServiceDep) -> None:
    try:
        svc.reject(proposal_id)
    except ProposalNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Proposta não encontrada") from None
    except ProposalConflict as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from None
