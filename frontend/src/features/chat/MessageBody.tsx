import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { formatLocator } from '../../lib/locator'
import type { Citation } from './api'

const REF = /\[(\d+(?:\s*,\s*\d+)*)\](?!\()/g

/** Troca [1] e [1, 3] por links internos #cite-n, que viram botões. */
function linkCitations(text: string, known: Set<number>): string {
  return text.replace(REF, (whole, nums: string) => {
    const ns = nums.split(',').map((n) => Number(n.trim()))
    if (!ns.every((n) => known.has(n))) return whole
    return ns.map((n) => `[${n}](#cite-${n})`).join('')
  })
}

type Props = {
  content: string
  citations: Citation[]
  onOpenCitation: (c: Citation) => void
}

export function MessageBody({ content, citations, onOpenCitation }: Props) {
  const byN = new Map(citations.map((c) => [c.n, c]))

  return (
    <div className="ego-markdown text-sm leading-relaxed text-zinc-200">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => {
            const m = href?.match(/^#cite-(\d+)$/)
            const cite = m ? byN.get(Number(m[1])) : undefined
            if (cite) {
              return (
                <button
                  onClick={() => onOpenCitation(cite)}
                  title={`${cite.source_title} · ${formatLocator(cite.locator)}\n\n${cite.text}`}
                  className="mx-0.5 inline-flex h-4 min-w-4 -translate-y-px items-center justify-center rounded bg-violet-600/30 px-1 align-middle text-[10px] font-semibold text-violet-200 hover:bg-violet-500/60"
                >
                  {children}
                </button>
              )
            }
            return (
              <a href={href} target="_blank" rel="noreferrer" className="text-violet-300 underline">
                {children}
              </a>
            )
          },
        }}
      >
        {linkCitations(content, new Set(byN.keys()))}
      </ReactMarkdown>
    </div>
  )
}
