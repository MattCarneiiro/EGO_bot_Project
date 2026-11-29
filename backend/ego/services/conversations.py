"""Conversas com o EGO: histórico persistido e envio de mensagens com RAG."""

import logging
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ego.chat.agent import run_agent
from ego.chat.citations import CitationRegistry, describe_passage
from ego.chat.prompt import build_system, load_persona
from ego.chat.tools import ToolBox
from ego.core.config import Settings
from ego.db.models import ChatMessage, Conversation
from ego.llm import LLMError, LLMProvider, Message
from ego.services.proposals import ProposalService
from ego.services.sources import SourceNotFound, SourceService

log = logging.getLogger(__name__)

DEFAULT_TITLE = "Nova conversa"
TITLE_CHARS = 60


class ConversationNotFound(LookupError):
    pass


def message_out(m: ChatMessage) -> dict[str, Any]:
    return {
        "id": m.id,
        "role": m.role,
        "content": m.content,
        "citations": m.citations,
        "created_at": m.created_at.isoformat(),
    }


class ConversationService:
    def __init__(
        self, db: Session, sources: SourceService, llm: LLMProvider, settings: Settings
    ) -> None:
        self.db = db
        self.sources = sources
        self.llm = llm
        self.settings = settings

    def list(self) -> list[Conversation]:
        return list(self.db.scalars(select(Conversation).order_by(Conversation.updated_at.desc())))

    def get(self, conv_id: str) -> Conversation:
        conv = self.db.get(Conversation, conv_id)
        if not conv:
            raise ConversationNotFound(conv_id)
        return conv

    def create(self, title: str | None = None) -> Conversation:
        conv = Conversation(title=title or DEFAULT_TITLE)
        self.db.add(conv)
        self.db.commit()
        return conv

    def rename(self, conv_id: str, title: str) -> Conversation:
        conv = self.get(conv_id)
        conv.title = title
        self.db.commit()
        return conv

    def delete(self, conv_id: str) -> None:
        self.db.delete(self.get(conv_id))
        self.db.commit()

    def send(
        self, conv_id: str, text: str, active_source_id: str | None = None
    ) -> Iterator[dict[str, Any]]:
        """Grava a mensagem, roda o agente e grava a resposta.

        Gera eventos para o frontend acompanhar: user_message, status*,
        e por fim assistant_message ou error.
        """
        conv = self.get(conv_id)
        history = conv.messages[-self.settings.chat_history_messages :]

        user = self._append(conv, "user", text)
        if conv.title == DEFAULT_TITLE and len(conv.messages) == 1:
            conv.title = _make_title(text)
        self.db.commit()
        yield {"type": "user_message", "message": message_out(user)}

        registry = CitationRegistry()
        yield {"type": "status", "text": "Consultando a memória"}
        context = self._initial_context(text, registry)
        system = build_system(
            load_persona(self.settings.persona_file), self._describe(active_source_id)
        )
        messages = [Message(role=m.role, content=m.content) for m in history]  # type: ignore[arg-type]
        messages.append(Message(role="user", content=f"{context}\n\n{text}"))

        answer = ""
        try:
            for ev in run_agent(
                self.llm,
                system=system,
                messages=messages,
                toolbox=ToolBox(self.sources, registry, ProposalService(self.db, self.sources)),
                max_steps=self.settings.chat_max_tool_steps,
            ):
                if ev.type == "status":
                    yield {"type": "status", "text": ev.text}
                elif ev.type == "event":
                    yield ev.data
                else:
                    answer = ev.text
        except LLMError as e:
            log.warning("Falha no provedor de IA: %s", e)
            yield {"type": "error", "detail": str(e)}
            return

        cited = registry.used_in(answer)
        assistant = self._append(
            conv, "assistant", answer, citations=[c.model_dump(mode="json") for c in cited]
        )
        self.db.commit()
        yield {"type": "assistant_message", "message": message_out(assistant)}

    # --- auxiliares ------------------------------------------------------

    def _append(
        self,
        conv: Conversation,
        role: str,
        content: str,
        citations: list[dict[str, Any]] | None = None,
    ) -> ChatMessage:
        seq = (
            self.db.scalar(
                select(func.max(ChatMessage.seq)).where(ChatMessage.conversation_id == conv.id)
            )
            or 0
        ) + 1
        msg = ChatMessage(
            conversation=conv, seq=seq, role=role, content=content, citations=citations or []
        )
        self.db.add(msg)
        conv.updated_at = msg.created_at = datetime.now(UTC)
        self.db.flush()
        return msg

    def _initial_context(self, text: str, registry: CitationRegistry) -> str:
        # No máx. 2 trechos por fonte: a resposta enxerga mais referências diferentes.
        found = self.sources.search(text, k=self.settings.chat_initial_hits, max_per_source=2)
        if not found:
            return "(Nenhum trecho das fontes parece relevante.)\n\nMensagem do Criador:"
        lines = ["Trechos das fontes do Criador encontrados para esta mensagem:"]
        for hit, title, kind in found:
            n = registry.add(
                source_id=hit.source_id,
                source_title=title,
                source_kind=kind,
                locator=hit.locator,
                text=hit.text,
            )
            lines.append(f"[{n}] {title} ({describe_passage(kind, hit.locator)}): {hit.text}")
        lines.append("\nMensagem do Criador:")
        return "\n".join(lines)

    def _describe(self, source_id: str | None) -> str | None:
        if not source_id:
            return None
        try:
            src = self.sources.get(source_id)
        except SourceNotFound:
            return None
        extra = f", {src.meta.get('page_count')} págs." if src.meta.get("page_count") else ""
        return f"“{src.title}” ({src.kind.value}{extra}, id={src.id})"


def _make_title(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= TITLE_CHARS else line[: TITLE_CHARS - 1].rstrip() + "…"
