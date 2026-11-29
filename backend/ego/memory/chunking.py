"""Recorte de texto em trechos com localização.

Cada tipo de fonte tem seu recortador. Todos devolvem `ChunkIn` com um
`locator` que o frontend usa para levar o usuário ao ponto exato.
"""

import re

from ego.memory.base import ChunkIn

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
