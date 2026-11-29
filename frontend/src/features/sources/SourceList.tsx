import { useRef, useState } from 'react'
import { originOf } from '../../lib/origin'
import { useCreateNote, useSources, useUploadPdf } from './api'

type Props = {
  activeId: string | null
  onSelect: (id: string) => void
}

export function SourceList({ activeId, onSelect }: Props) {
  const sources = useSources()
  const createNote = useCreateNote()
  const upload = useUploadPdf()
  const fileInput = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)

  const newNote = () =>
    createNote.mutate(
      { title: 'Nova nota', content: '' },
      { onSuccess: (note) => onSelect(note.id) },
    )

  const uploadFiles = (files: FileList | null) => {
    const pdfs = Array.from(files ?? []).filter(
      (f) => f.type === 'application/pdf' || f.name.toLowerCase().endsWith('.pdf'),
    )
    pdfs.forEach((f, i) =>
      // Abre o último enviado.
      upload.mutate(f, { onSuccess: (src) => i === pdfs.length - 1 && onSelect(src.id) }),
    )
  }

  return (
    <div
      className={`flex h-full flex-col ${dragging ? 'bg-violet-950/30 ring-2 ring-violet-500 ring-inset' : ''}`}
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault()
        setDragging(false)
        uploadFiles(e.dataTransfer.files)
      }}
    >
      <div className="flex items-center gap-1.5 px-3 py-3">
        <h2 className="flex-1 text-xs font-semibold uppercase tracking-wider text-zinc-400">
          Fontes
        </h2>
        <button
          onClick={() => fileInput.current?.click()}
          disabled={upload.isPending}
          className="rounded-md border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-200 hover:bg-zinc-800 disabled:opacity-50"
        >
          {upload.isPending ? 'Enviando…' : '+ PDF'}
        </button>
        <button
          onClick={newNote}
          disabled={createNote.isPending}
          className="rounded-md bg-violet-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-violet-500 disabled:opacity-50"
        >
          + Nota
        </button>
        <input
          ref={fileInput}
          type="file"
          accept="application/pdf,.pdf"
          multiple
          hidden
          onChange={(e) => {
            uploadFiles(e.target.files)
            e.target.value = ''
          }}
        />
      </div>

      {upload.isError && (
        <p className="mx-3 mb-2 rounded bg-red-950/50 px-2 py-1 text-xs text-red-300">
          Falha no upload: {upload.error.message}
        </p>
      )}

      <div className="flex-1 overflow-y-auto px-2 pb-2">
        {sources.isLoading && <p className="px-2 text-sm text-zinc-500">Carregando…</p>}
        {sources.isError && (
          <p className="px-2 text-sm text-red-400">Backend fora do ar? {sources.error.message}</p>
        )}
        {sources.data?.length === 0 && (
          <p className="px-2 text-sm text-zinc-500">
            Nada aqui ainda. Crie uma nota ou arraste PDFs para cá.
          </p>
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
                <span
                  title={originOf(s.meta) === 'user' ? undefined : 'Nota derivada: aparece depois das fontes originais'}
                  className={`w-7 shrink-0 text-[10px] font-semibold ${
                    s.kind === 'pdf'
                      ? 'text-red-400'
                      : originOf(s.meta) === 'user'
                        ? 'text-sky-400'
                        : 'text-zinc-500'
                  }`}
                >
                  {s.kind === 'pdf' ? 'PDF' : originOf(s.meta) === 'ego' ? 'EGO' : 'NOTA'}
                </span>
                <span className="truncate">{s.title}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
