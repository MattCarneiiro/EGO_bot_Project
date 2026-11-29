import { useEffect, useRef, useState } from 'react'
import {
  ANNOTATION_COLORS,
  useDeleteAnnotation,
  useExportAnnotations,
  useUpdateAnnotation,
} from './api'
import type { Annotation } from './api'

type Props = {
  sourceId: string
  annotations: Annotation[]
  /** Anotação recém-criada pelo "Comentar": já abre com o campo focado. */
  focusId: string | null
  onGoTo: (a: Annotation) => void
  onOpenSource: (id: string) => void
}

export function AnnotationsPanel({ sourceId, annotations, focusId, onGoTo, onOpenSource }: Props) {
  const exportNote = useExportAnnotations(sourceId)

  return (
    <aside className="flex w-72 shrink-0 flex-col border-l border-zinc-800 bg-zinc-950">
      <div className="flex items-center justify-between border-b border-zinc-800 px-3 py-2">
        <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
          Anotações ({annotations.length})
        </span>
        <button
          onClick={() => exportNote.mutate(undefined, { onSuccess: (n) => onOpenSource(n.id) })}
          disabled={annotations.length === 0 || exportNote.isPending}
          title="Cria uma nota com todos os destaques e comentários, para escrever a partir deles"
          className="rounded px-2 py-0.5 text-xs text-violet-300 hover:bg-violet-950 disabled:opacity-40"
        >
          {exportNote.isPending ? 'Criando…' : 'Virar nota'}
        </button>
      </div>
      {exportNote.isError && (
        <p className="px-3 py-1 text-xs text-red-400">{exportNote.error.message}</p>
      )}
      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-2">
        {annotations.length === 0 && (
          <p className="p-2 text-xs leading-relaxed text-zinc-500">
            Selecione um trecho do PDF e escolha uma cor para destacar. Destaques e comentários
            entram na busca e no chat.
          </p>
        )}
        {annotations.map((a) => (
          <AnnotationCard
            key={a.id}
            sourceId={sourceId}
            annotation={a}
            autoFocus={a.id === focusId}
            onGoTo={() => onGoTo(a)}
          />
        ))}
      </div>
    </aside>
  )
}

function AnnotationCard({
  sourceId,
  annotation: a,
  autoFocus,
  onGoTo,
}: {
  sourceId: string
  annotation: Annotation
  autoFocus: boolean
  onGoTo: () => void
}) {
  const update = useUpdateAnnotation(sourceId)
  const del = useDeleteAnnotation(sourceId)
  const [comment, setComment] = useState(a.comment)
  const ref = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    if (autoFocus) ref.current?.focus()
  }, [autoFocus])

  const save = () => {
    if (comment.trim() !== a.comment) update.mutate({ id: a.id, comment })
  }

  return (
    <div className={`ego-ann-card ego-ann-card-${a.color} rounded-md border border-zinc-800 bg-zinc-900 p-2`}>
      <button onClick={onGoTo} className="block w-full text-left" title="Ir para o trecho">
        <span className="text-[10px] text-zinc-500">pág. {a.page}</span>
        <p className="line-clamp-4 text-xs leading-relaxed text-zinc-200">“{a.quote}”</p>
      </button>
      <textarea
        ref={ref}
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        onBlur={save}
        rows={comment ? 2 : 1}
        placeholder="Comentário…"
        className="mt-1.5 w-full resize-y rounded bg-zinc-950 px-2 py-1 text-xs text-zinc-200 outline-none placeholder:text-zinc-600 focus:ring-1 focus:ring-violet-500"
      />
      <div className="mt-1 flex items-center gap-1.5">
        {ANNOTATION_COLORS.map((c) => (
          <button
            key={c.value}
            title={c.label}
            onClick={() => update.mutate({ id: a.id, color: c.value })}
            className={`ego-swatch ego-swatch-${c.value} h-3 w-3 rounded-full ${
              a.color === c.value ? 'ring-2 ring-white/70' : 'opacity-60 hover:opacity-100'
            }`}
          />
        ))}
        <span className="ml-auto text-[10px] text-zinc-600">
          {update.isPending ? 'salvando…' : ''}
        </span>
        <button
          onClick={() => del.mutate(a.id)}
          className="text-[10px] text-zinc-500 hover:text-red-400"
        >
          apagar
        </button>
      </div>
    </div>
  )
}
