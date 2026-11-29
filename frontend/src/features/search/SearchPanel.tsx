import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api, unwrap } from '../../api/client'
import type { SearchHit } from '../../api/client'
import { AnnotationBadge } from '../../lib/AnnotationBadge'
import { formatLocator, isAnnotation } from '../../lib/locator'
import { OriginBadge } from '../../lib/OriginBadge'

type Props = { onOpen: (hit: SearchHit) => void }

/** Busca direta na memória, sem passar pela IA. */
export function SearchPanel({ onOpen }: Props) {
  const [input, setInput] = useState('')
  const [q, setQ] = useState('')

  useEffect(() => {
    const t = window.setTimeout(() => setQ(input.trim()), 300)
    return () => window.clearTimeout(t)
  }, [input])

  const results = useQuery({
    queryKey: ['search', q],
    // No máx. 2 trechos por fonte: a lista mostra mais referências diferentes.
    queryFn: () =>
      unwrap(api.GET('/api/search', { params: { query: { q, k: 10, per_source: 2 } } })),
    enabled: q.length > 0,
  })

  return (
    <div className="flex h-full flex-col">
      <div className="px-3 py-3">
        <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-zinc-400">
          Memória
        </h2>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Buscar em todas as fontes…"
          className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white outline-none focus:border-violet-500"
        />
      </div>
      <div className="flex-1 space-y-2 overflow-y-auto px-3 pb-3">
        {results.isError && <p className="text-sm text-red-400">{results.error.message}</p>}
        {q && results.data?.length === 0 && (
          <p className="text-sm text-zinc-500">Nada encontrado.</p>
        )}
        {results.data?.map((hit, i) => (
          <button
            key={`${hit.source_id}-${i}`}
            onClick={() => onOpen(hit)}
            className="block w-full rounded-md border border-zinc-800 bg-zinc-900/60 p-3 text-left hover:border-violet-500/60"
          >
            <div className="mb-1 flex flex-wrap items-center justify-between gap-x-2 gap-y-1 text-xs">
              <span className="min-w-0 max-w-full truncate font-medium text-violet-300">
                {hit.source_title}
              </span>
              <span className="ml-auto flex shrink-0 items-center gap-1.5 text-zinc-500">
                {isAnnotation(hit.locator) && <AnnotationBadge />}
                <OriginBadge origin={hit.source_origin} />
                <MatchBadge matchedBy={hit.matched_by} />
                {formatLocator(hit.locator)}
              </span>
            </div>
            <p className="line-clamp-3 text-sm text-zinc-300">{hit.text}</p>
          </button>
        ))}
      </div>
    </div>
  )
}

/** Como o trecho foi achado: pelo sentido, pela palavra exata, ou pelos dois. */
function MatchBadge({ matchedBy }: { matchedBy: SearchHit['matched_by'] }) {
  const semantic = matchedBy.includes('semantic')
  const keyword = matchedBy.includes('keyword')
  const [label, title, cls] =
    semantic && keyword
      ? ['sentido + termo', 'Achado pelo sentido e pelas palavras exatas', 'text-emerald-400']
      : semantic
        ? ['sentido', 'Achado pelo sentido, sem as palavras exatas', 'text-sky-400']
        : ['termo', 'Achado pelas palavras exatas', 'text-amber-400']
  return (
    <span title={title} className={`text-[10px] ${cls}`}>
      {label}
    </span>
  )
}
