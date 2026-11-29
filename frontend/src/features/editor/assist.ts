/** Pedidos prontos do editor para o EGO. Viram mensagens no chat. */

export type AssistAction = { id: string; label: string; hint: string }

export const SELECTION_ACTIONS: AssistAction[] = [
  { id: 'improve', label: 'Melhorar', hint: 'Mais claro e fluido, mantendo sua voz' },
  { id: 'shorten', label: 'Encurtar', hint: 'Mais direto' },
  { id: 'expand', label: 'Expandir com fontes', hint: 'Desenvolve usando suas fontes e anotações' },
  { id: 'refs', label: 'Referências', hint: 'O que nas suas fontes sustenta ou contradiz isso' },
]

export const NOTE_ACTIONS: AssistAction[] = [
  { id: 'review', label: 'Revisar', hint: 'Clareza, lógica e afirmações sem fonte' },
  { id: 'continue', label: 'Continuar', hint: 'Propõe a continuação do texto' },
  { id: 'refs-note', label: 'Sugerir referências', hint: 'Fontes para cada afirmação' },
]

// Seleções maiores que isso não cabem bem numa proposta de trecho.
export const MAX_SELECTION = 6000

type Note = { id: string; title: string }

export function buildPrompt(action: string, note: Note, selection: string): string {
  const ref = `a nota “${note.title}” (id=${note.id})`
  const inNote = `Na nota “${note.title}” (id=${note.id})`
  const quoted = `\n\n«${selection}»`
  const asSnippet =
    ' Proponha a edição com propor_edicao usando como trecho_original exatamente o trecho abaixo.'
  switch (action) {
    case 'improve':
      return `${inNote}, melhore a clareza e a fluidez deste trecho, mantendo minha voz.${asSnippet}${quoted}`
    case 'shorten':
      return `${inNote}, deixe este trecho mais curto e direto, sem perder o conteúdo.${asSnippet}${quoted}`
    case 'expand':
      return `${inNote}, expanda este trecho usando o que está nas minhas fontes e anotações, citando-as no texto como (Título, pág. X).${asSnippet}${quoted}`
    case 'refs':
      return `Quais das minhas fontes e anotações sustentam ou contradizem este trecho da nota “${note.title}” (id=${note.id})? Liste com citações. Não edite a nota.${quoted}`
    case 'review':
      return `Revise ${ref} inteira: aponte problemas de clareza, de lógica e afirmações sem fonte. Proponha correções pontuais com propor_edicao (uma por trecho).`
    case 'continue':
      return `Leia ${ref} e proponha a continuação do texto a partir de onde parei, usando minhas fontes quando fizer sentido. Use propor_edicao com o último parágrafo como trecho_original, repetindo-o e acrescentando a continuação.`
    case 'refs-note':
      return `Sugira referências das minhas fontes e anotações para as afirmações de ${ref}. Não edite a nota; liste por afirmação, com citações.`
  }
  return ''
}
