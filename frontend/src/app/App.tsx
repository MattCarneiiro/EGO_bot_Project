import { useState } from 'react'
import type { SearchHit } from '../api/client'
import { SearchPanel } from '../features/search/SearchPanel'
import { SourceList } from '../features/sources/SourceList'
import { HealthBadge } from '../features/system/HealthBadge'
import { SourceView } from '../features/workspace/SourceView'
import { makeTarget } from '../features/workspace/target'
import type { Target } from '../features/workspace/target'

export function App() {
  const [target, setTarget] = useState<Target | null>(null)

  const openHit = (hit: SearchHit) => {
    const loc = hit.locator as { page?: number }
    setTarget(makeTarget(hit.source_id, { page: loc.page, highlight: hit.text }))
  }

  return (
    <div className="flex h-screen flex-col bg-zinc-950 text-zinc-100">
      <header className="flex items-center justify-between border-b border-zinc-800 px-4 py-2">
        <span className="font-mono text-sm font-bold tracking-widest">EGO</span>
        <HealthBadge />
      </header>

      <main className="grid min-h-0 flex-1 grid-cols-[260px_1fr_340px]">
        <aside className="min-h-0 border-r border-zinc-800">
          <SourceList
            activeId={target?.sourceId ?? null}
            onSelect={(id) => setTarget(makeTarget(id))}
          />
        </aside>

        <section className="min-h-0 min-w-0">
          {target ? (
            <SourceView target={target} onDeleted={() => setTarget(null)} />
          ) : (
            <div className="flex h-full items-center justify-center text-sm text-zinc-500">
              Selecione ou crie uma fonte.
            </div>
          )}
        </section>

        <aside className="min-h-0 border-l border-zinc-800">
          <SearchPanel onOpen={openHit} />
        </aside>
      </main>
    </div>
  )
}
