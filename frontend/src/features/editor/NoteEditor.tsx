import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { SourceDetail } from '../../api/client'
import { useAcceptProposal, useProposals, useRejectProposal } from '../proposals/api'
import { ProposalCard } from '../proposals/ProposalCard'
import { originOf } from '../../lib/origin'
import { useDeleteSource, useSetOrigin, useUpdateNote } from '../sources/api'
import { buildPrompt, MAX_SELECTION, NOTE_ACTIONS, SELECTION_ACTIONS } from './assist'

const AUTOSAVE_MS = 800

type Props = {
  note: SourceDetail
  onDeleted: () => void
  /** Manda um pedido para o chat do EGO (ações rápidas do editor). */
  onAsk: (prompt: string) => void
}

export function NoteEditor({ note, onDeleted, onAsk }: Props) {
  const [title, setTitle] = useState(note.title)
  const [content, setContent] = useState(note.content)
  const [preview, setPreview] = useState(false)
  const [selection, setSelection] = useState('')
  const update = useUpdateNote(note.id)
  const del = useDeleteSource()
  const proposals = useProposals(note.id)
  const accept = useAcceptProposal(note.id)
  const reject = useRejectProposal(note.id)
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

  const acceptProposal = async (id: string) => {
    // Salva o que estiver pendente antes, para a proposta ser comparada com o texto real.
    window.clearTimeout(timer.current)
    if (dirty) await update.mutateAsync({ title, content })
    accept.mutate(id, { onSuccess: (n) => setContent(n.content) })
  }

  const trackSelection = (el: HTMLTextAreaElement) =>
    setSelection(el.value.slice(el.selectionStart, el.selectionEnd).trim())

  const ask = (action: string) => onAsk(buildPrompt(action, { id: note.id, title }, selection))

  const status = update.isPending
    ? 'Salvando…'
    : update.isError
      ? 'Erro ao salvar'
      : dirty
        ? 'Não salvo'
        : 'Salvo e indexado'
  const pending = proposals.data ?? []
  const tooLong = selection.length > MAX_SELECTION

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
        <OriginToggle noteId={note.id} meta={note.meta} />
        <button
          onClick={() => setPreview((p) => !p)}
          className={`rounded px-2 py-0.5 text-xs ${preview ? 'bg-zinc-800 text-white' : 'text-zinc-500 hover:text-zinc-200'}`}
        >
          {preview ? 'Editar' : 'Visualizar'}
        </button>
        <button
          onClick={() => {
            if (confirm(`Apagar "${note.title}"?`)) del.mutate(note.id, { onSuccess: onDeleted })
          }}
          className="text-xs text-zinc-500 hover:text-red-400"
        >
          Apagar
        </button>
      </div>

      {/* Ações rápidas: sobre a seleção, ou sobre a nota inteira. */}
      <div className="flex flex-wrap items-center gap-1.5 border-b border-zinc-800 px-6 py-1.5 text-xs">
        <span className="mr-1 text-violet-300">EGO</span>
        {selection && !preview ? (
          <>
            <span className="mr-1 text-zinc-500">
              {tooLong ? 'Seleção grande demais' : `Seleção (${selection.length} car.):`}
            </span>
            {!tooLong &&
              SELECTION_ACTIONS.map((a) => (
                <AssistButton key={a.id} label={a.label} hint={a.hint} onClick={() => ask(a.id)} />
              ))}
          </>
        ) : (
          NOTE_ACTIONS.map((a) => (
            <AssistButton key={a.id} label={a.label} hint={a.hint} onClick={() => ask(a.id)} />
          ))
        )}
        {!selection && !preview && (
          <span className="ml-auto text-zinc-600">Selecione um trecho para mais opções</span>
        )}
      </div>

      {pending.length > 0 && (
        <div className="max-h-[45%] space-y-2 overflow-y-auto border-b border-zinc-800 bg-zinc-950 px-6 py-3">
          {accept.isError && (
            <p className="text-xs text-red-400">Não deu para aplicar: {accept.error.message}</p>
          )}
          {pending.map((p) => (
            <ProposalCard
              key={p.id}
              proposal={p}
              busy={accept.isPending || reject.isPending}
              onAccept={() => acceptProposal(p.id)}
              onReject={() => reject.mutate(p.id)}
            />
          ))}
        </div>
      )}

      {preview ? (
        <div className="ego-markdown min-h-0 flex-1 overflow-y-auto px-6 py-4">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
        </div>
      ) : (
        <textarea
          value={content}
          onChange={(e) => setContent(e.target.value)}
          onSelect={(e) => trackSelection(e.currentTarget)}
          placeholder="Escreva em markdown. Tudo aqui entra na memória do EGO."
          className="flex-1 resize-none bg-transparent px-6 py-4 font-mono text-sm leading-relaxed text-zinc-200 outline-none"
        />
      )}
    </div>
  )
}

function AssistButton({ label, hint, onClick }: { label: string; hint: string; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      title={hint}
      // Não tira o foco do texto: a seleção continua visível.
      onMouseDown={(e) => e.preventDefault()}
      className="rounded-full border border-zinc-700 px-2.5 py-0.5 text-zinc-300 hover:border-violet-500 hover:text-white"
    >
      {label}
    </button>
  )
}

/** Mostra se a nota é sua ou derivada e deixa trocar (só muda a prioridade na busca). */
function OriginToggle({ noteId, meta }: { noteId: string; meta: unknown }) {
  const setOrigin = useSetOrigin(noteId)
  const origin = originOf(meta)
  const derived = origin !== 'user'
  return (
    <button
      onClick={() => setOrigin.mutate(derived ? 'user' : 'ego')}
      disabled={setOrigin.isPending}
      title={
        derived
          ? 'Nota derivada: aparece na busca e no chat depois das suas anotações, PDFs e notas. Clique para tornar sua.'
          : 'Nota sua: compete de igual com os PDFs. Clique para marcar como gerada pelo EGO.'
      }
      className={`rounded border px-2 py-0.5 text-xs ${
        derived
          ? 'border-zinc-600 text-zinc-300 hover:border-violet-500'
          : 'border-transparent text-zinc-500 hover:text-zinc-200'
      }`}
    >
      {origin === 'ego'
        ? 'Gerada pelo EGO · tornar minha'
        : origin === 'annotations'
          ? 'Cópia das anotações · tornar minha'
          : 'Minha nota'}
    </button>
  )
}
