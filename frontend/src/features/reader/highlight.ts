/** Destaque de trechos na camada de texto do PDF.
 *
 * O texto indexado (extraído no backend) e os pedaços de texto do pdf.js
 * não batem caractere a caractere, então comparamos sem espaços, acentos
 * nem maiúsculas: um pedaço é destacado se aparece dentro do trecho.
 */

const MIN_ITEM_CHARS = 4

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

export function makeHighlighter(passage: string | undefined) {
  const target = passage ? normalize(passage) : ''
  return ({ str }: { str: string }): string => {
    const safe = escapeHtml(str)
    if (!target) return safe
    const item = normalize(str)
    if (item.length < MIN_ITEM_CHARS || !target.includes(item)) return safe
    return `<mark class="ego-hit">${safe}</mark>`
  }
}
