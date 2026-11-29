"""Extração de texto de PDF, página a página."""

import io
import logging
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PdfReadError

log = logging.getLogger(__name__)


class InvalidPdf(ValueError):
    pass


@dataclass
class ExtractedPdf:
    pages: list[str]
    title: str | None

    @property
    def pages_without_text(self) -> list[int]:
        """Páginas (1-based) sem texto extraível, normalmente escaneadas."""
        return [i for i, p in enumerate(self.pages, start=1) if not p.strip()]


def extract_pdf(data: bytes) -> ExtractedPdf:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise InvalidPdf("PDF protegido por senha.")
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            try:
                pages.append(_normalize(page.extract_text() or ""))
            except Exception:  # uma página quebrada não derruba o documento
                log.warning("Falha ao extrair a página %d", i, exc_info=True)
                pages.append("")
        meta_title = reader.metadata.title if reader.metadata else None
    except PdfReadError as e:
        raise InvalidPdf(f"Arquivo não é um PDF válido: {e}") from e
    if not pages:
        raise InvalidPdf("PDF sem páginas.")
    return ExtractedPdf(pages=pages, title=(meta_title or "").strip() or None)


def _normalize(text: str) -> str:
    # Remove o separador de páginas caso apareça no texto, e espaços sobrando por linha.
    lines = (line.strip() for line in text.replace("\f", " ").splitlines())
    return "\n".join(line for line in lines if line)
