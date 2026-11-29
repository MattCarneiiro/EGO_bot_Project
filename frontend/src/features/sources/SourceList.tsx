import { useCreateNote, useSources } from './api'

type Props = {
  activeId: string | null
  onSelect: (id: string) => void
}

export function SourceList({ activeId, onSelect }: Props) {
  const sources = useSources()
  const createNote = useCreateNote()

  const newNote = () =>
    createNote.mutate({ title: 'Nova nota', content: '' }, { onSuccess: (note) => onSelect(note.id) })

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between px-3 py-3">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">Fontes</h2>
        <button
          onClick={newNote}
          disabled={createNote.isPending}
          className="rounded-md bg-violet-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-violet-500 disabled:opacity-50"
        >
          + Nota
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-2 pb-2">
        {sources.isLoading && <p className="px-2 text-sm text-zinc-500">Carregando…</p>}
        {sources.isError && (
          <p className="px-2 text-sm text-red-400">Backend fora do ar? {sources.error.message}</p>
        )}
        {sources.data?.length === 0 && (
          <p className="px-2 text-sm text-zinc-500">Nada aqui ainda. Crie uma nota.</p>
        )}
        <ul className="space-y-0.5">
          {sources.data?.map((s) => (
            <li key={s.id}>
              <button
                onClick={() => onSelect(s.id)}
                className={`flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm ${
                  s.id === activeId ? 'bg-zinc-800 text-white' : 'text-zinc-300 hover:bg-zinc-800/60'
                }`}
              >
                <span className="text-xs text-zinc-500">{s.kind === 'pdf' ? 'PDF' : 'MD'}</span>
                <span className="truncate">{s.title}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
