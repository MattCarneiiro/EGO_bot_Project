"""Ferramentas que o modelo pode chamar durante uma resposta.

Cada ferramenta devolve texto para o modelo e registra os trechos que
entregou no CitationRegistry, para que possam ser citados como [n].
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ego.chat.citations import CitationRegistry, describe_passage
from ego.db.models import Source, SourceKind
from ego.llm import ToolCall, ToolSpec
from ego.services.proposals import ProposalService
from ego.services.sources import (
    SourceNotFound,
    SourceService,
    annotation_locator,
    annotation_text,
)

MAX_READ_CHARS = 24_000
MAX_READ_PAGES = 15
MAX_ANNOTATIONS = 80


@dataclass
class ToolResult:
    output: str
    # Frase curta para o usuário acompanhar o que o EGO está fazendo.
    status: str
    # Evento para a interface (ex.: proposta criada), repassado no stream do chat.
    event: dict[str, Any] | None = None


class ToolBox:
    def __init__(
        self,
        sources: SourceService,
        registry: CitationRegistry,
        proposals: ProposalService | None = None,
    ) -> None:
        self.sources = sources
        self.registry = registry
        self.proposals = proposals
        self._handlers: dict[str, Callable[..., ToolResult]] = {
            "buscar_memoria": self.buscar_memoria,
            "ler_fonte": self.ler_fonte,
            "listar_fontes": self.listar_fontes,
            "listar_anotacoes": self.listar_anotacoes,
        }
        if proposals is not None:
            self._handlers["propor_edicao"] = self.propor_edicao
            self._handlers["criar_nota"] = self.criar_nota

    @property
    def specs(self) -> list[ToolSpec]:
        return [
            ToolSpec(
                name="buscar_memoria",
                description="Busca trechos nas fontes do Criador (PDFs e notas) pelo sentido "
                "e por palavras exatas, em qualquer idioma. Use termos diferentes dos já "
                "tentados; para levantar referências, use max_por_fonte=1.",
                parameters={
                    "type": "object",
                    "properties": {
                        "consulta": {"type": "string", "description": "O que procurar."},
                        "limite": {"type": "integer", "description": "Máx. de trechos (1-10)."},
                        "max_por_fonte": {
                            "type": "integer",
                            "description": "Máx. de trechos de uma mesma fonte (padrão 2).",
                        },
                    },
                    "required": ["consulta"],
                },
            ),
            ToolSpec(
                name="ler_fonte",
                description="Lê o texto de uma fonte. Para PDFs, informe o intervalo de "
                f"páginas (no máximo {MAX_READ_PAGES} por leitura).",
                parameters={
                    "type": "object",
                    "properties": {
                        "fonte_id": {"type": "string"},
                        "pagina_inicial": {"type": "integer"},
                        "pagina_final": {"type": "integer"},
                    },
                    "required": ["fonte_id"],
                },
            ),
            ToolSpec(
                name="listar_anotacoes",
                description="Lista os trechos que o Criador destacou e comentou. Sem fonte_id, "
                "traz as anotações de todas as fontes. Use quando ele perguntar o que marcou, "
                "ou para escrever a partir das anotações dele.",
                parameters={
                    "type": "object",
                    "properties": {"fonte_id": {"type": "string"}},
                },
            ),
            ToolSpec(
                name="listar_fontes",
                description="Lista todas as fontes do Criador com id, tipo, título e páginas.",
                parameters={"type": "object", "properties": {}},
            ),
        ] + (self._writing_specs() if self.proposals is not None else [])

    @staticmethod
    def _writing_specs() -> list[ToolSpec]:
        return [
            ToolSpec(
                name="propor_edicao",
                description="Propõe uma edição numa NOTA do Criador. Nada muda até ele aceitar "
                "no editor. Para mudar só um pedaço, passe trecho_original (copiado EXATAMENTE "
                "da nota, único) e texto_novo com o substituto. Sem trecho_original, texto_novo "
                "substitui a nota inteira. Leia a nota com ler_fonte antes.",
                parameters={
                    "type": "object",
                    "properties": {
                        "nota_id": {"type": "string"},
                        "texto_novo": {"type": "string"},
                        "trecho_original": {"type": "string"},
                        "justificativa": {
                            "type": "string",
                            "description": "Uma frase dizendo o que mudou e por quê.",
                        },
                    },
                    "required": ["nota_id", "texto_novo", "justificativa"],
                },
            ),
            ToolSpec(
                name="criar_nota",
                description="Cria uma nota nova (rascunho, resumo, roteiro, lista de "
                "referências). Use markdown. Ao usar fontes, cite no texto como "
                "(Título, pág. X).",
                parameters={
                    "type": "object",
                    "properties": {
                        "titulo": {"type": "string"},
                        "conteudo": {"type": "string"},
                    },
                    "required": ["titulo", "conteudo"],
                },
            ),
        ]

    def run(self, call: ToolCall) -> ToolResult:
        handler = self._handlers.get(call.name)
        if not handler:
            return ToolResult(f"Ferramenta desconhecida: {call.name}", "Ferramenta desconhecida")
        try:
            return handler(**call.arguments)
        except TypeError as e:  # argumentos errados vindos do modelo
            return ToolResult(f"Argumentos inválidos para {call.name}: {e}", "Erro de ferramenta")

    # --- ferramentas -----------------------------------------------------

    def buscar_memoria(
        self, consulta: str, limite: int = 5, max_por_fonte: int = 2, **_: Any
    ) -> ToolResult:
        limite = max(1, min(int(limite), 10))
        found = self.sources.search(consulta, k=limite, max_per_source=max(1, int(max_por_fonte)))
        if not found:
            return ToolResult("Nenhum trecho encontrado.", f"Buscando “{consulta}”")
        lines = []
        for hit, title, kind in found:
            n = self.registry.add(
                source_id=hit.source_id,
                source_title=title,
                source_kind=kind,
                locator=hit.locator,
                text=hit.text,
            )
            lines.append(f"[{n}] {title} ({describe_passage(kind, hit.locator)}): {hit.text}")
        return ToolResult("\n\n".join(lines), f"Buscando “{consulta}”")

    def ler_fonte(
        self,
        fonte_id: str,
        pagina_inicial: int | None = None,
        pagina_final: int | None = None,
        **_: Any,
    ) -> ToolResult:
        try:
            src = self.sources.get(fonte_id)
        except SourceNotFound:
            return ToolResult(
                f"Fonte {fonte_id} não existe. Use listar_fontes.", "Fonte não encontrada"
            )
        if src.kind == SourceKind.pdf:
            return self._read_pdf(src, pagina_inicial, pagina_final)
        n = self._cite(src, {}, src.content)
        text = src.content[:MAX_READ_CHARS] or "(nota vazia)"
        cut = "\n[...texto cortado]" if len(src.content) > MAX_READ_CHARS else ""
        return ToolResult(f"[{n}] {src.title} (nota):\n{text}{cut}", f"Lendo “{src.title}”")

    def listar_fontes(self, **_: Any) -> ToolResult:
        items = self.sources.list()
        if not items:
            return ToolResult("O Criador ainda não tem fontes.", "Listando fontes")
        lines = []
        for s in items:
            extra = f", {s.meta.get('page_count')} págs." if s.kind == SourceKind.pdf else ""
            lines.append(f"- id={s.id} | {s.kind.value}{extra} | {s.title}")
        return ToolResult("\n".join(lines), "Listando fontes")

    def listar_anotacoes(self, fonte_id: str | None = None, **_: Any) -> ToolResult:
        if fonte_id:
            try:
                sources = [self.sources.get(fonte_id)]
            except SourceNotFound:
                return ToolResult(f"Fonte {fonte_id} não existe.", "Fonte não encontrada")
            label = f"Lendo suas anotações em “{sources[0].title}”"
        else:
            sources = [s for s in self.sources.list() if s.annotations]
            label = "Lendo suas anotações"
        blocks = []
        for src in sources:
            for a in src.annotations:
                n = self.registry.add(
                    source_id=src.id,
                    source_title=src.title,
                    source_kind=src.kind,
                    locator=annotation_locator(a),
                    text=annotation_text(a.quote, a.comment),
                )
                where = f"pág. {a.page}" if a.page else "nota"
                comment = f"\n  Comentário do Criador: {a.comment}" if a.comment else ""
                blocks.append(f"[{n}] {src.title} ({where}): “{a.quote}”{comment}")
                if len(blocks) >= MAX_ANNOTATIONS:
                    break
        if not blocks:
            return ToolResult("Nenhuma anotação encontrada.", label)
        return ToolResult("\n\n".join(blocks), label)

    def propor_edicao(
        self,
        nota_id: str,
        texto_novo: str,
        justificativa: str = "",
        trecho_original: str | None = None,
        **_: Any,
    ) -> ToolResult:
        assert self.proposals is not None
        try:
            p = self.proposals.propose(nota_id, texto_novo, justificativa, trecho_original)
        except SourceNotFound:
            return ToolResult(f"Nota {nota_id} não existe.", "Nota não encontrada")
        except ValueError as e:
            # Volta para o modelo corrigir (ex.: trecho não encontrado).
            return ToolResult(f"Proposta recusada: {e}", "Ajustando a proposta")
        title = p.source.title
        return ToolResult(
            "Proposta enviada ao editor do Criador; ele vai aceitar ou rejeitar. "
            "Diga a ele o que propôs, sem repetir o texto inteiro.",
            f"Propondo edição em “{title}”",
            event={
                "type": "proposal_created",
                "proposal_id": p.id,
                "note_id": p.source_id,
                "note_title": title,
            },
        )

    def criar_nota(self, titulo: str, conteudo: str, **_: Any) -> ToolResult:
        titulo = " ".join(titulo.split())[:300] or "Rascunho do EGO"
        note = self.sources.create_note(titulo, conteudo)
        return ToolResult(
            f"Nota criada: id={note.id}, título “{note.title}”.",
            f"Criando a nota “{note.title}”",
            event={"type": "note_created", "note_id": note.id, "note_title": note.title},
        )

    # --- auxiliares ------------------------------------------------------

    def _read_pdf(self, src: Source, start: int | None, end: int | None) -> ToolResult:
        pages = src.pages
        total = len(pages)
        first = max(1, start or 1)
        last = min(total, end or first + MAX_READ_PAGES - 1, first + MAX_READ_PAGES - 1)
        if first > total:
            return ToolResult(f"O PDF tem só {total} páginas.", f"Lendo “{src.title}”")
        out, used = [], 0
        for p in range(first, last + 1):
            text = pages[p - 1].strip()
            if not text:
                out.append(f"(pág. {p} sem texto extraível)")
                continue
            if used + len(text) > MAX_READ_CHARS:
                out.append(f"[...parou na pág. {p - 1} pelo limite de tamanho]")
                last = p - 1
                break
            n = self._cite(src, {"page": p}, text)
            out.append(f"[{n}] pág. {p}:\n{text}")
            used += len(text)
        label = f"Lendo “{src.title}”, págs. {first}–{last}"
        header = f"{src.title} (PDF, {total} págs.), páginas {first} a {last}:\n\n"
        return ToolResult(header + "\n\n".join(out), label)

    def _cite(self, src: Source, locator: dict[str, Any], text: str) -> int:
        return self.registry.add(
            source_id=src.id,
            source_title=src.title,
            source_kind=src.kind,
            locator=locator,
            text=text,
        )
