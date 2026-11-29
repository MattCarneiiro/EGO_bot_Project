import { lazy, Suspense } from 'react'
import { NoteEditor } from '../editor/NoteEditor'
import { useSource } from '../sources/api'
import type { Target } from './target'

// O pdf.js é pesado: só carrega quando um PDF é aberto.
const PdfReader = lazy(() =>
  import('../reader/PdfReader').then((m) => ({ default: m.PdfReader })),
)

type Props = {
  target: Target
  onDeleted: () => void
  onOpenSource: (id: string) => void
  onAsk: (prompt: string) => void
}

/** Abre qualquer fonte no visualizador certo para o tipo dela. */
export function SourceView({ target, onDeleted, onOpenSource, onAsk }: Props) {
  const source = useSource(target.sourceId)

  if (source.isLoading) return <Centered>Carregando…</Centered>
  if (source.isError || !source.data) return <Centered>Fonte não encontrada.</Centered>

  const src = source.data
  switch (src.kind) {
    case 'note':
      // key: reinicia o estado local ao trocar de nota.
      return <NoteEditor key={src.id} note={src} onDeleted={onDeleted} onAsk={onAsk} />
    case 'pdf':
      return (
        <Suspense fallback={<Centered>Abrindo leitor…</Centered>}>
          <PdfReader
            key={src.id}
            source={src}
            target={target}
            onDeleted={onDeleted}
            onOpenSource={onOpenSource}
          />
        </Suspense>
      )
  }
}

function Centered({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex h-full items-center justify-center text-sm text-zinc-500">{children}</div>
  )
}
