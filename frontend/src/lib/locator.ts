/** Texto curto para onde um trecho está na fonte: "pág. 4", "Ideias · §2". */
export function formatLocator(locator: unknown): string {
  const loc = (locator ?? {}) as { page?: number; section?: string; paragraph?: number }
  if (loc.page) return `pág. ${loc.page}`
  const parts = [loc.section, loc.paragraph && `§${loc.paragraph}`].filter(Boolean)
  return parts.length ? parts.join(' · ') : 'nota'
}
