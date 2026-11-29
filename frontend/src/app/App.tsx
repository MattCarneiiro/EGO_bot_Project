import { useState } from 'react'
import type { SearchHit } from '../api/client'
import { ChatPanel } from '../features/chat/ChatPanel'
import type { ChatRequest } from '../features/chat/ChatPanel'
import { SearchPanel } from '../features/search/SearchPanel'
import { SourceList } from '../features/sources/SourceList'
import { HealthBadge } from '../features/system/HealthBadge'
import { SourceView } from '../features/workspace/SourceView'
import { makeTarget } from '../features/workspace/target'
import type { Target } from '../features/workspace/target'

type SideTab = 'chat' | 'search'

export function App() {
  const [target, setTarget] = useState<Target | null>(null)
  const [tab, setTab] = useState<SideTab>('chat')
  const [chatRequest, setChatRequest] = useState<ChatRequest | null>(null)

  // Ações do editor viram mensagens no chat.
  const askEgo = (text: string) => {
    setTab('chat')
    setChatRequest({ text, nonce: Date.now() })
  }
  const openSource = (id: string) => setTarget(makeTarget(id))

  // Resultado de busca e citação do chat levam ao mesmo lugar: fonte + página + trecho.
  const openPassage = (p: { source_id: string; locator: unknown; text: string }) => {
    const loc = p.locator as { page?: number }
    setTarget(makeTarget(p.source_id, { page: loc.page, highlight: p.text }))
  }

  return (
    <div className="flex h-screen flex-col bg-zinc-950 text-zinc-100">
      <header className="flex items-center justify-between border-b border-zinc-800 px-4 py-2">
        <span className="font-mono text-sm font-bold tracking-widest">EGO</span>
        <HealthBadge />
      </header>

      <main className="grid min-h-0 flex-1 grid-cols-[240px_1fr_380px]">
        <aside className="min-h-0 border-r border-zinc-800">
          <SourceList
            activeId={target?.sourceId ?? null}
            onSelect={(id) => setTarget(makeTarget(id))}
          />
        </aside>

        <section className="min-h-0 min-w-0">
          {target ? (
            <SourceView
              target={target}
              onDeleted={() => setTarget(null)}
              onOpenSource={openSource}
              onAsk={askEgo}
            />
          ) : (
            <div className="flex h-full items-center justify-center text-sm text-zinc-500">
              Selecione ou crie uma fonte.
            </div>
          )}
        </section>

        <aside className="flex min-h-0 flex-col border-l border-zinc-800">
          <nav className="flex border-b border-zinc-800 text-xs">
            {(['chat', 'search'] as const).map((t) => (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={`flex-1 py-2 font-medium uppercase tracking-wider ${
                  tab === t
                    ? 'border-b-2 border-violet-500 text-white'
                    : 'text-zinc-500 hover:text-zinc-300'
                }`}
              >
                {t === 'chat' ? 'Chat' : 'Busca'}
              </button>
            ))}
          </nav>
          {/* Os dois ficam montados para não perder estado ao trocar de aba. */}
          <div className={tab === 'chat' ? 'min-h-0 flex-1' : 'hidden'}>
            <ChatPanel
              activeSourceId={target?.sourceId ?? null}
              onOpenCitation={openPassage}
              onOpenSource={openSource}
              request={chatRequest}
            />
          </div>
          <div className={tab === 'search' ? 'min-h-0 flex-1' : 'hidden'}>
            <SearchPanel onOpen={(hit: SearchHit) => openPassage(hit)} />
          </div>
        </aside>
      </main>
    </div>
  )
}
