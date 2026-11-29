/** Destaques na camada de texto do PDF.
 *
 * O texto guardado (extraído no backend ou selecionado pelo usuário) e os
 * pedaços de texto do pdf.js não batem caractere a caractere, então
 * comparamos sem espaços, acentos nem maiúsculas. Um pedaço é destacado se
 * está dentro do trecho, ou se o trecho (curto) está dentro dele.
 */

const MIN_CHARS = 4

export type Mark = { text: string; className: string }

export function normalize(s: string): string {
  return s
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/\s+/g, '')
}

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`)
}

/** Monta o renderizador do react-pdf. A primeira marca que casar vence. */
export function makeHighlighter(marks: Mark[]) {
  const targets = marks
    .map((m) => ({ norm: normalize(m.text), className: m.className }))
    .filter((t) => t.norm.length >= MIN_CHARS)
  return ({ str }: { str: string }): string => {
    const safe = escapeHtml(str)
    const item = normalize(str)
    if (item.length < MIN_CHARS) return safe
    const hit = targets.find((t) => t.norm.includes(item) || item.includes(t.norm))
    return hit ? `<mark class="${hit.className}">${safe}</mark>` : safe
  }
}
