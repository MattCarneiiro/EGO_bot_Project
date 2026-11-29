"""Propostas de edição: o EGO sugere, o Criador decide."""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ego.db.models import EditProposal, ProposalStatus, Source, SourceKind
from ego.services.sources import SourceService


class ProposalNotFound(LookupError):
    pass


class ProposalConflict(RuntimeError):
    """A nota mudou de um jeito que a proposta não se aplica mais."""


@dataclass
class ProposalPreview:
    proposal: EditProposal
    current_content: str
    proposed_content: str | None  # None = não dá mais para aplicar
    problem: str | None = None


class ProposalService:
    def __init__(self, db: Session, sources: SourceService) -> None:
        self.db = db
        self.sources = sources

    # --- criação (usada pelas ferramentas do chat) ------------------------

    def propose(
        self,
        note_id: str,
        new_text: str,
        justification: str = "",
        original_snippet: str | None = None,
    ) -> EditProposal:
        note = self._note(note_id)
        snippet = original_snippet if original_snippet and original_snippet.strip() else None
        if snippet is not None:
            count = note.content.count(snippet)
            if count == 0:
                raise ValueError(
                    "O trecho_original não foi encontrado na nota. Copie-o exatamente "
                    "(use ler_fonte para ver o texto atual)."
                )
            if count > 1:
                raise ValueError(
                    "O trecho_original aparece mais de uma vez; inclua mais contexto para "
                    "ele ficar único."
                )
        elif new_text == note.content:
            raise ValueError("O texto proposto é igual ao atual.")
        proposal = EditProposal(
            source_id=note.id,
            original_snippet=snippet,
            new_text=new_text,
            base_content=note.content,
            justification=justification.strip(),
        )
        self.db.add(proposal)
        self.db.commit()
        return proposal

    # --- consulta ---------------------------------------------------------

    def pending_for(self, note_id: str) -> list[ProposalPreview]:
        note = self._note(note_id)
        rows = self.db.scalars(
            select(EditProposal)
            .where(
                EditProposal.source_id == note.id,
                EditProposal.status == ProposalStatus.pending,
            )
            .order_by(EditProposal.created_at)
        )
        return [self.preview(p, note) for p in rows]

    def preview(self, proposal: EditProposal, note: Source | None = None) -> ProposalPreview:
        note = note or self._note(proposal.source_id)
        try:
            proposed = self._apply(proposal, note.content)
            return ProposalPreview(proposal, note.content, proposed)
        except ProposalConflict as e:
            return ProposalPreview(proposal, note.content, None, str(e))

    # --- decisão ----------------------------------------------------------

    def accept(self, proposal_id: str) -> Source:
        proposal = self._pending(proposal_id)
        note = self._note(proposal.source_id)
        new_content = self._apply(proposal, note.content)  # levanta ProposalConflict
        self.sources.update_note(note.id, content=new_content)
        proposal.status = ProposalStatus.accepted
        proposal.resolved_at = datetime.now(UTC)
        self.db.commit()
        return note

    def reject(self, proposal_id: str) -> None:
        proposal = self._pending(proposal_id)
        proposal.status = ProposalStatus.rejected
        proposal.resolved_at = datetime.now(UTC)
        self.db.commit()

    # --- auxiliares -------------------------------------------------------

    @staticmethod
    def _apply(proposal: EditProposal, current: str) -> str:
        if proposal.original_snippet is not None:
            count = current.count(proposal.original_snippet)
            if count != 1:
                raise ProposalConflict(
                    "O trecho que a proposta altera foi modificado ou removido da nota."
                )
            return current.replace(proposal.original_snippet, proposal.new_text, 1)
        if current != proposal.base_content:
            raise ProposalConflict("A nota foi editada depois da proposta.")
        return proposal.new_text

    def _pending(self, proposal_id: str) -> EditProposal:
        proposal = self.db.get(EditProposal, proposal_id)
        if not proposal:
            raise ProposalNotFound(proposal_id)
        if proposal.status != ProposalStatus.pending:
            raise ProposalConflict("Esta proposta já foi resolvida.")
        return proposal

    def _note(self, note_id: str) -> Source:
        src = self.sources.get(note_id)
        if src.kind != SourceKind.note:
            raise ValueError("Só notas podem receber propostas de edição; PDFs são só leitura.")
        return src
