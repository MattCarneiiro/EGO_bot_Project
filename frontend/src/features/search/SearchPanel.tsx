import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api, unwrap } from '../../api/client'
import type { SearchHit } from '../../api/client'

function formatLocator(hit: SearchHit): string {
  const loc = hit.locator as { page?: number; section?: string; paragraph?: number }
  if (loc.page) return `pág. ${loc.page}`
  return [loc.section, loc.paragraph && `§${loc.paragraph}`].filter(Boolean).join(' · ')
}

type Props = { onOpen: (sourceId: string) => void }

/** Busca na memória. Na fase 3 este painel vira o chat com citações. */
export function SearchPanel({ onOpen }: Props) {
  const [input, setInput] = useState('')
  const [q, setQ] = useState('')

  useEffect(() => {
    const t = window.setTimeout(() => setQ(input.trim()), 300)
    return () => window.clearTimeout(t)
  }, [input])

  const results = useQuery({
    queryKey: ['search', q],
    queryFn: () => unwrap(api.GET('/api/search', { params: { query: { q, k: 8 } } })),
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
            onClick={() => onOpen(hit.source_id)}
            className="block w-full rounded-md border border-zinc-800 bg-zinc-900/60 p-3 text-left hover:border-violet-500/60"
          >
            <div className="mb-1 flex items-center justify-between gap-2 text-xs">
              <span className="truncate font-medium text-violet-300">{hit.source_title}</span>
              <span className="shrink-0 text-zinc-500">{formatLocator(hit)}</span>
            </div>
            <p className="line-clamp-3 text-sm text-zinc-300">{hit.text}</p>
          </button>
        ))}
      </div>
    </div>
  )
}
