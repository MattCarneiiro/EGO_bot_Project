"""Anotações: trechos destacados nas fontes, com comentário opcional.

Toda mudança reindexa as anotações da fonte na memória, para que entrem
na busca e no chat como "anotação do Criador".
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ego.db.models import Annotation, AnnotationColor, Source, SourceKind, SourceOrigin
from ego.services.sources import SourceService

MAX_QUOTE_CHARS = 5000


class AnnotationNotFound(LookupError):
    pass


class AnnotationService:
    def __init__(self, db: Session, sources: SourceService) -> None:
        self.db = db
        self.sources = sources

    def list_for(self, source_id: str) -> list[Annotation]:
        return list(self.sources.get(source_id).annotations)

    def list_all(self, limit: int = 200) -> list[tuple[Annotation, str]]:
        """Anotações mais recentes de todas as fontes, com o título da fonte."""
        rows = self.db.execute(
            select(Annotation, Source.title)
            .join(Source, Source.id == Annotation.source_id)
            .order_by(Annotation.updated_at.desc())
            .limit(limit)
        ).all()
        return [(a, title) for a, title in rows]

    def get(self, annotation_id: str) -> Annotation:
        ann = self.db.get(Annotation, annotation_id)
        if not ann:
            raise AnnotationNotFound(annotation_id)
        return ann

    def create(
        self,
        source_id: str,
        *,
        quote: str,
        page: int | None = None,
        comment: str = "",
        color: AnnotationColor = AnnotationColor.yellow,
    ) -> Annotation:
        src = self.sources.get(source_id)
        quote = " ".join(quote.split())
        if not quote:
            raise ValueError("O trecho destacado está vazio.")
        if len(quote) > MAX_QUOTE_CHARS:
            raise ValueError(f"Trecho grande demais (máx. {MAX_QUOTE_CHARS} caracteres).")
        if src.kind == SourceKind.pdf:
            total = src.meta.get("page_count") or len(src.pages)
            if page is None or not 1 <= page <= total:
                raise ValueError(f"Página inválida: o PDF tem {total} páginas.")
        ann = Annotation(source=src, page=page, quote=quote, comment=comment.strip(), color=color)
        self.db.add(ann)
        self.db.flush()
        self.sources.reindex_annotations(src)
        self.db.commit()
        return ann

    def update(
        self,
        annotation_id: str,
        *,
        comment: str | None = None,
        color: AnnotationColor | None = None,
    ) -> Annotation:
        ann = self.get(annotation_id)
        if color is not None:
            ann.color = color
        if comment is not None and comment.strip() != ann.comment:
            ann.comment = comment.strip()
            self.db.flush()
            self.sources.reindex_annotations(ann.source)
        self.db.commit()
        return ann

    def delete(self, annotation_id: str) -> None:
        ann = self.get(annotation_id)
        src = ann.source
        src.annotations.remove(ann)  # delete-orphan apaga a linha
        self.db.flush()
        self.sources.reindex_annotations(src)
        self.db.commit()

    def export_note(self, source_id: str) -> Source:
        """Cria uma nota com todas as anotações da fonte, pronta para virar texto."""
        src = self.sources.get(source_id)
        if not src.annotations:
            raise ValueError("Esta fonte ainda não tem anotações.")
        lines = [f"# Anotações — {src.title}", ""]
        for a in src.annotations:
            where = f"pág. {a.page}" if a.page else "nota"
            lines.append(f"> “{a.quote}”")
            lines.append(f"> — {src.title}, {where}")
            lines.append("")
            if a.comment:
                lines.append(a.comment)
                lines.append("")
        return self.sources.create_note(
            f"Anotações — {src.title}",
            "\n".join(lines).rstrip() + "\n",
            tags=list(src.tags),
            origin=SourceOrigin.annotations,
        )
