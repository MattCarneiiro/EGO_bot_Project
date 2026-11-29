/** Origem de uma fonte: do usuário (padrão) ou derivada, com prioridade menor na busca. */

export type Origin = 'user' | 'ego' | 'annotations'

export function originOf(meta: unknown): Origin {
  const o = (meta as { origin?: string } | null)?.origin
  return o === 'ego' || o === 'annotations' ? o : 'user'
}
