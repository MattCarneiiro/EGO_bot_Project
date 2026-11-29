type Locator = { page?: number; section?: string; paragraph?: number; annotation_id?: string }

/** Texto curto para onde um trecho está na fonte: "pág. 4", "Ideias · §2". */
export function formatLocator(locator: unknown): string {
  const loc = (locator ?? {}) as Locator
  if (loc.page) return `pág. ${loc.page}`
  const parts = [loc.section, loc.paragraph && `§${loc.paragraph}`].filter(Boolean)
  return parts.length ? parts.join(' · ') : 'nota'
}

/** O trecho é uma anotação (destaque/comentário) do usuário? */
export function isAnnotation(locator: unknown): boolean {
  return !!(locator as Locator | null)?.annotation_id
}
