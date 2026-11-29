import { diffWords } from 'diff'
import { useMemo } from 'react'
import type { Proposal } from './api'

type Props = {
  proposal: Proposal
  busy: boolean
  onAccept: () => void
  onReject: () => void
}

/** Uma proposta do EGO: o que muda (diff por palavra) e os botões de decisão. */
export function ProposalCard({ proposal: p, busy, onAccept, onReject }: Props) {
  const stale = p.proposed_content === null
  // Proposta de trecho: mostra só o trecho. Nota inteira: mostra a nota inteira.
  const [before, after] = p.original_snippet
    ? [p.original_snippet, p.new_text]
    : [p.current_content, p.new_text]
  const parts = useMemo(() => diffWords(before, after), [before, after])

  return (
    <div
      className={`rounded-lg border p-3 ${
        stale ? 'border-zinc-700 bg-zinc-900/60' : 'border-violet-500/40 bg-violet-950/20'
      }`}
    >
      <div className="mb-2 flex items-start gap-2">
        <div className="flex-1">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-violet-300">
            Proposta do EGO · {p.original_snippet ? 'trecho' : 'nota inteira'}
          </p>
          {p.justification && <p className="mt-0.5 text-xs text-zinc-300">{p.justification}</p>}
          {stale && <p className="mt-0.5 text-xs text-amber-300">{p.problem}</p>}
        </div>
        {!stale && (
          <button
            onClick={onAccept}
            disabled={busy}
            className="rounded bg-violet-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-violet-500 disabled:opacity-50"
          >
            Aceitar
          </button>
        )}
        <button
          onClick={onReject}
          disabled={busy}
          className="rounded px-2.5 py-1 text-xs text-zinc-400 hover:bg-zinc-800 hover:text-white disabled:opacity-50"
        >
          {stale ? 'Descartar' : 'Rejeitar'}
        </button>
      </div>
      <div className="max-h-56 overflow-y-auto rounded bg-zinc-950 p-2 font-mono text-xs leading-relaxed whitespace-pre-wrap">
        {parts.map((part, i) => (
          <span
            key={i}
            className={
              part.added
                ? 'bg-emerald-500/20 text-emerald-200'
                : part.removed
                  ? 'bg-red-500/15 text-red-300 line-through'
                  : 'text-zinc-400'
            }
          >
            {part.value}
          </span>
        ))}
      </div>
    </div>
  )
}
