"""Recorte de texto em trechos com localização.

Cada tipo de fonte tem seu recortador. Todos devolvem `ChunkIn` com um
`locator` que o frontend usa para levar o usuário ao ponto exato.
"""

import re

from ego.memory.base import ChunkIn

# Mude quando o recorte mudar: força reindexação de tudo no próximo boot.
CHUNKER_VERSION = "1"

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


def chunk_markdown(text: str, max_chars: int = 1200) -> list[ChunkIn]:
    """Divide uma nota por seção (títulos markdown) e parágrafo.

    Parágrafos curtos da mesma seção são agrupados até `max_chars`,
    para que cada trecho tenha contexto suficiente.
    """
    chunks: list[ChunkIn] = []
    section = ""
    buf: list[str] = []
    first_par = 1
    par = 0

    def flush() -> None:
        nonlocal buf
        if buf:
            chunks.append(
                ChunkIn(
                    text="\n\n".join(buf),
                    locator={"section": section, "paragraph": first_par},
                )
            )
            buf = []

    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        if not block:
            continue
        lines = block.splitlines()
        m = _HEADING.match(lines[0])
        if m:
            flush()
            section = m.group(2).strip()
            par = 0
            block = "\n".join(lines[1:]).strip()
            if not block:
                continue
        par += 1
        if not buf:
            first_par = par
        if buf and sum(len(b) for b in buf) + len(block) > max_chars:
            flush()
            first_par = par
        buf.append(block)
    flush()
    return chunks


def chunk_pages(pages: list[str], max_chars: int = 1200, overlap: int = 200) -> list[ChunkIn]:
    """Divide um documento paginado. Cada trecho fica dentro de uma página só,
    para que a citação aponte para a página exata. Páginas longas viram
    janelas com sobreposição, cortadas em fim de frase ou espaço."""
    chunks: list[ChunkIn] = []
    for page_num, raw in enumerate(pages, start=1):
        text = " ".join(raw.split())
        start = 0
        while start < len(text):
            end = min(start + max_chars, len(text))
            if end < len(text):
                end = _best_cut(text, start, end)
            chunks.append(ChunkIn(text=text[start:end].strip(), locator={"page": page_num}))
            if end >= len(text):
                break
            start = max(end - overlap, start + 1)
            # Começa a próxima janela numa palavra inteira.
            while start < end and not text[start - 1].isspace():
                start += 1
    return [c for c in chunks if c.text]


def _best_cut(text: str, start: int, end: int) -> int:
    window = text[start:end]
    floor = len(window) // 2
    for sep in (". ", "? ", "! ", "; ", " "):
        i = window.rfind(sep)
        if i >= floor:
            return start + i + len(sep)
    return end
