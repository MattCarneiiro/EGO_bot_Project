import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Document, Page, pdfjs } from 'react-pdf'
import 'react-pdf/dist/Page/AnnotationLayer.css'
import 'react-pdf/dist/Page/TextLayer.css'
import type { SourceDetail } from '../../api/client'
import { ANNOTATION_COLORS, useAnnotations, useCreateAnnotation } from '../annotations/api'
import type { Annotation, AnnotationColor } from '../annotations/api'
import { AnnotationsPanel } from '../annotations/AnnotationsPanel'
import { sourceFileUrl, useDeleteSource, useRenameSource } from '../sources/api'
import type { Target } from '../workspace/target'
import { makeHighlighter } from './highlight'
import type { Mark } from './highlight'

// O worker precisa ser configurado no mesmo módulo que usa o react-pdf.
// Servido localmente pelo Vite (nada de CDN): funciona offline.
pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  'pdfjs-dist/build/pdf.worker.min.mjs',
  import.meta.url,
).toString()

const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2]
const PANEL_KEY = 'ego.annotationsPanel'

type Selection = { text: string; top: number; left: number }

type Props = {
  source: SourceDetail
  target: Target
  onDeleted: () => void
  onOpenSource: (id: string) => void
}

export function PdfReader({ source, target, onDeleted, onOpenSource }: Props) {
  const meta = source.meta as { page_count?: number; pages_without_text?: number[] }
  const [numPages, setNumPages] = useState<number>(meta.page_count ?? 0)
  const [page, setPage] = useState(target.page ?? 1)
  const [zoom, setZoom] = useState(1)
  const [width, setWidth] = useState(0)
  const [highlight, setHighlight] = useState(target.highlight)
  const [seenNonce, setSeenNonce] = useState(target.nonce)
  const [selection, setSelection] = useState<Selection | null>(null)
  const [panelOpen, setPanelOpen] = useState(() => localStorage.getItem(PANEL_KEY) !== '0')
  const [focusId, setFocusId] = useState<string | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const pageAreaRef = useRef<HTMLDivElement>(null)

  const annotations = useAnnotations(source.id)
  const createAnnotation = useCreateAnnotation(source.id)

  // Nova navegação para este mesmo PDF (ex.: outro resultado de busca):
  // ajusta o estado durante o render, sem efeito em cascata.
  if (target.nonce !== seenNonce) {
    setSeenNonce(target.nonce)
    setPage(target.page ?? 1)
    setHighlight(target.highlight)
  }

  useEffect(() => {
    localStorage.setItem(PANEL_KEY, panelOpen ? '1' : '0')
  }, [panelOpen])

  // A página ocupa a largura disponível; o zoom multiplica a partir disso.
  useEffect(() => {
    const el = scrollRef.current
    if (!el) return
    const ro = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width) - 48))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const go = useCallback(
    (p: number) => {
      const next = Math.min(Math.max(1, p), numPages || 1)
      setPage(next)
      setHighlight(undefined)
      setSelection(null)
      scrollRef.current?.scrollTo({ top: 0 })
    },
    [numPages],
  )

  // Setas do teclado trocam de página (fora de campos de texto).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA') return
      if (e.key === 'ArrowRight' || e.key === 'PageDown') go(page + 1)
      if (e.key === 'ArrowLeft' || e.key === 'PageUp') go(page - 1)
      if (e.key === 'Escape') setSelection(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go, page])

  // Seleção de texto na página: mostra a barrinha de destacar acima dela.
  const onMouseUp = () => {
    const sel = window.getSelection()
    const text = sel?.toString().trim() ?? ''
    const area = pageAreaRef.current
    if (!sel || !text || !area || sel.rangeCount === 0) return setSelection(null)
    const range = sel.getRangeAt(0)
    const inTextLayer = (range.commonAncestorContainer.parentElement ?? null)?.closest(
      '.react-pdf__Page__textContent, .react-pdf__Page',
    )
    if (!inTextLayer) return setSelection(null)
    const rect = range.getBoundingClientRect()
    const box = area.getBoundingClientRect()
    setSelection({
      text,
      top: rect.top - box.top - 44,
      left: Math.max(0, rect.left - box.left + rect.width / 2 - 110),
    })
  }

  const annotate = (color: AnnotationColor, withComment = false) => {
    if (!selection) return
    createAnnotation.mutate(
      { quote: selection.text, page, color, comment: '' },
      {
        onSuccess: (a) => {
          if (withComment) {
            setPanelOpen(true)
            setFocusId(a.id)
          }
        },
      },
    )
    window.getSelection()?.removeAllRanges()
    setSelection(null)
  }

  const goToAnnotation = (a: Annotation) => {
    if (a.page && a.page !== page) go(a.page)
    setHighlight(a.quote)
  }

  // Destaques desta página: busca/citação (roxo) por cima das anotações (cores delas).
  const marks: Mark[] = useMemo(
    () => [
      ...(highlight ? [{ text: highlight, className: 'ego-hit' }] : []),
      ...(annotations.data ?? [])
        .filter((a) => a.page === page)
        .map((a) => ({ text: a.quote, className: `ego-ann ego-ann-${a.color}` })),
    ],
    [highlight, annotations.data, page],
  )
  const textRenderer = useMemo(() => makeHighlighter(marks), [marks])
  const noText = meta.pages_without_text?.includes(page)
  const total = annotations.data?.length ?? 0

  return (
    <div className="flex h-full flex-col">
      <ReaderHeader source={source} onDeleted={onDeleted} />

      <div className="flex items-center gap-3 border-b border-zinc-800 px-6 py-2 text-xs text-zinc-400">
        <button
          onClick={() => go(page - 1)}
          disabled={page <= 1}
          className="hover:text-white disabled:opacity-30"
        >
          ◀
        </button>
        <span>
          Página{' '}
          <input
            key={page}
            defaultValue={page}
            onKeyDown={(e) => e.key === 'Enter' && go(Number(e.currentTarget.value) || page)}
            className="w-10 rounded bg-zinc-900 px-1 text-center text-zinc-200 outline-none"
          />{' '}
          de {numPages || '?'}
        </span>
        <button
          onClick={() => go(page + 1)}
          disabled={page >= numPages}
          className="hover:text-white disabled:opacity-30"
        >
          ▶
        </button>
        <span className="ml-auto flex items-center gap-2">
          <button
            onClick={() => setZoom(ZOOMS[Math.max(0, ZOOMS.indexOf(zoom) - 1)])}
            className="hover:text-white"
          >
            −
          </button>
          <span className="w-10 text-center">{Math.round(zoom * 100)}%</span>
          <button
            onClick={() => setZoom(ZOOMS[Math.min(ZOOMS.length - 1, ZOOMS.indexOf(zoom) + 1)])}
            className="hover:text-white"
          >
            +
          </button>
          <button
            onClick={() => setPanelOpen((o) => !o)}
            className={`ml-2 rounded px-2 py-0.5 ${panelOpen ? 'bg-zinc-800 text-white' : 'hover:text-white'}`}
          >
            Anotações{total ? ` (${total})` : ''}
          </button>
        </span>
      </div>

      {noText && (
        <div className="border-b border-amber-900/50 bg-amber-950/40 px-6 py-1.5 text-xs text-amber-300">
          Esta página não tem texto extraível (provavelmente escaneada) e não entra na busca.
        </div>
      )}
      {createAnnotation.isError && (
        <div className="border-b border-red-900/50 bg-red-950/40 px-6 py-1.5 text-xs text-red-300">
          Não foi possível salvar o destaque: {createAnnotation.error.message}
        </div>
      )}

      <div className="flex min-h-0 flex-1">
        <div
          ref={scrollRef}
          onMouseUp={onMouseUp}
          className="min-h-0 min-w-0 flex-1 overflow-auto bg-zinc-900 px-6 py-6"
        >
          <div ref={pageAreaRef} className="relative">
            {selection && (
              <SelectionToolbar
                top={selection.top}
                left={selection.left}
                onPick={(c) => annotate(c)}
                onComment={() => annotate('yellow', true)}
              />
            )}
            <Document
              file={sourceFileUrl(source.id)}
              onLoadSuccess={({ numPages }) => setNumPages(numPages)}
              loading={<p className="text-center text-sm text-zinc-500">Abrindo PDF…</p>}
              error={
                <p className="text-center text-sm text-red-400">Não foi possível abrir o PDF.</p>
              }
              className="flex justify-center"
            >
              {width > 0 && (
                <Page
                  pageNumber={page}
                  width={width * zoom}
                  customTextRenderer={textRenderer}
                  loading={<div style={{ height: width * 1.3 }} />}
                  className="shadow-2xl"
                />
              )}
            </Document>
          </div>
        </div>

        {panelOpen && (
          <AnnotationsPanel
            sourceId={source.id}
            annotations={annotations.data ?? []}
            focusId={focusId}
            onGoTo={goToAnnotation}
            onOpenSource={onOpenSource}
          />
        )}
      </div>
    </div>
  )
}

function SelectionToolbar({
  top,
  left,
  onPick,
  onComment,
}: {
  top: number
  left: number
  onPick: (c: AnnotationColor) => void
  onComment: () => void
}) {
  // onMouseDown com preventDefault: clicar na barra não desfaz a seleção.
  return (
    <div
      style={{ top, left }}
      onMouseDown={(e) => e.preventDefault()}
      onMouseUp={(e) => e.stopPropagation()}
      className="absolute z-20 flex items-center gap-1.5 rounded-full border border-zinc-700 bg-zinc-950/95 px-2.5 py-1.5 shadow-xl"
    >
      {ANNOTATION_COLORS.map((c) => (
        <button
          key={c.value}
          title={`Destacar em ${c.label.toLowerCase()}`}
          onClick={() => onPick(c.value)}
          className={`ego-swatch ego-swatch-${c.value} h-4 w-4 rounded-full hover:scale-110`}
        />
      ))}
      <span className="mx-0.5 h-4 w-px bg-zinc-700" />
      <button onClick={onComment} className="px-1 text-xs text-zinc-200 hover:text-white">
        Comentar
      </button>
    </div>
  )
}

function ReaderHeader({ source, onDeleted }: { source: SourceDetail; onDeleted: () => void }) {
  const [title, setTitle] = useState(source.title)
  const rename = useRenameSource(source.id)
  const del = useDeleteSource()

  const commit = () => {
    const t = title.trim()
    if (t && t !== source.title) rename.mutate(t)
    else setTitle(source.title)
  }

  return (
    <div className="flex items-center gap-3 border-b border-zinc-800 px-6 py-3">
      <span className="rounded bg-red-900/40 px-1.5 py-0.5 text-[10px] font-semibold text-red-300">
        PDF
      </span>
      <input
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
        className="flex-1 bg-transparent text-lg font-semibold text-white outline-none"
      />
      <a
        href={sourceFileUrl(source.id)}
        download={(source.meta as { original_filename?: string }).original_filename}
        className="text-xs text-zinc-500 hover:text-zinc-200"
      >
        Baixar
      </a>
      <button
        onClick={() => {
          if (confirm(`Apagar "${source.title}"? O arquivo e as anotações também serão removidos.`))
            del.mutate(source.id, { onSuccess: onDeleted })
        }}
        className="text-xs text-zinc-500 hover:text-red-400"
      >
        Apagar
      </button>
    </div>
  )
}
