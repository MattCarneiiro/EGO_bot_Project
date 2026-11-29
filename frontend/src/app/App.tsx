import { useState } from 'react'
import { NoteEditor } from '../features/editor/NoteEditor'
import { SearchPanel } from '../features/search/SearchPanel'
import { SourceList } from '../features/sources/SourceList'
import { HealthBadge } from '../features/system/HealthBadge'

export function App() {
  const [activeId, setActiveId] = useState<string | null>(null)

  return (
    <div className="flex h-screen flex-col bg-zinc-950 text-zinc-100">
      <header className="flex items-center justify-between border-b border-zinc-800 px-4 py-2">
        <span className="font-mono text-sm font-bold tracking-widest">EGO</span>
        <HealthBadge />
      </header>

      <main className="grid min-h-0 flex-1 grid-cols-[240px_1fr_340px]">
        <aside className="min-h-0 border-r border-zinc-800">
          <SourceList activeId={activeId} onSelect={setActiveId} />
        </aside>

        <section className="min-h-0">
          {activeId ? (
            <NoteEditor id={activeId} onDeleted={() => setActiveId(null)} />
          ) : (
            <div className="flex h-full items-center justify-center text-sm text-zinc-500">
              Selecione ou crie uma fonte.
            </div>
          )}
        </section>

        <aside className="min-h-0 border-l border-zinc-800">
          <SearchPanel onOpen={setActiveId} />
        </aside>
      </main>
    </div>
  )
}
