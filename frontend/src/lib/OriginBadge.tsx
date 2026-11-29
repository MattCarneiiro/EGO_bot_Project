import type { Origin } from './origin'

const LABELS: Record<Exclude<Origin, 'user'>, { label: string; title: string }> = {
  ego: {
    label: 'gerada pelo EGO',
    title: 'Nota criada pela IA. Aparece depois das suas anotações, PDFs e notas.',
  },
  annotations: {
    label: 'cópia das anotações',
    title: 'Nota montada a partir das suas anotações. Aparece depois das fontes originais.',
  },
}

/** Selo discreto para notas derivadas; nada para o que é do usuário. */
export function OriginBadge({ origin }: { origin: Origin | string | undefined }) {
  if (origin !== 'ego' && origin !== 'annotations') return null
  const { label, title } = LABELS[origin]
  return (
    <span
      title={title}
      className="shrink-0 rounded border border-zinc-700 px-1 text-[10px] text-zinc-400"
    >
      {label}
    </span>
  )
}
