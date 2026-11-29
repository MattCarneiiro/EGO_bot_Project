import { useEffect, useRef, useState } from 'react'
import type { SourceDetail } from '../../api/client'
import { useDeleteSource, useUpdateNote } from '../sources/api'

const AUTOSAVE_MS = 800

type Props = { note: SourceDetail; onDeleted: () => void }

export function NoteEditor({ note, onDeleted }: Props) {
  const [title, setTitle] = useState(note.title)
  const [content, setContent] = useState(note.content)
  const update = useUpdateNote(note.id)
  const del = useDeleteSource()
  const timer = useRef<number | undefined>(undefined)

  const { mutate } = update
  const dirty = title !== note.title || content !== note.content

  // Salva sozinho um pouco depois que você para de digitar.
  useEffect(() => {
    if (!dirty || !title.trim()) return
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => mutate({ title, content }), AUTOSAVE_MS)
    return () => window.clearTimeout(timer.current)
  }, [title, content, dirty, mutate])

  const status = update.isPending
    ? 'Salvando…'
    : update.isError
      ? 'Erro ao salvar'
      : dirty
        ? 'Não salvo'
        : 'Salvo e indexado'

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 border-b border-zinc-800 px-6 py-3">
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="flex-1 bg-transparent text-lg font-semibold text-white outline-none"
          placeholder="Título"
        />
        <span className={`text-xs ${update.isError ? 'text-red-400' : 'text-zinc-500'}`}>
          {status}
        </span>
        <button
          onClick={() => {
            if (confirm(`Apagar "${note.title}"?`)) del.mutate(note.id, { onSuccess: onDeleted })
          }}
          className="text-xs text-zinc-500 hover:text-red-400"
        >
          Apagar
        </button>
      </div>
      <textarea
        value={content}
        onChange={(e) => setContent(e.target.value)}
        placeholder="Escreva em markdown. Tudo aqui entra na memória do EGO."
        className="flex-1 resize-none bg-transparent px-6 py-4 font-mono text-sm leading-relaxed text-zinc-200 outline-none"
      />
    </div>
  )
}
