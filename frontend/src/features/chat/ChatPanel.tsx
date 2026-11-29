import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import {
  chatKeys,
  streamMessage,
  useConversation,
  useConversations,
  useCreateConversation,
  useDeleteConversation,
} from './api'
import type { ChatMessage, Citation, ConversationDetail } from './api'
import { AnnotationBadge } from '../../lib/AnnotationBadge'
import { formatLocator, isAnnotation } from '../../lib/locator'
import { OriginBadge } from '../../lib/OriginBadge'
import { MessageBody } from './MessageBody'

const STORAGE_KEY = 'ego.activeConversation'

export type ChatRequest = { text: string; nonce: number }

type Props = {
  /** Fonte aberta no workspace: o EGO entende "isso", "este PDF". */
  activeSourceId: string | null
  onOpenCitation: (c: Citation) => void
  onOpenSource: (id: string) => void
  /** Pedido vindo de fora (ações do editor): é enviado assim que chega. */
  request: ChatRequest | null
}

type Pending = { user: ChatMessage; status: string; error?: string }
type Notice = { key: string; kind: 'proposal' | 'note'; noteId: string; title: string }

export function ChatPanel({ activeSourceId, onOpenCitation, onOpenSource, request }: Props) {
  const qc = useQueryClient()
  const conversations = useConversations()
  const createConv = useCreateConversation()
  const deleteConv = useDeleteConversation()
  const [convId, setConvId] = useState<string | null>(() => localStorage.getItem(STORAGE_KEY))
  const conversation = useConversation(convId)
  const [input, setInput] = useState('')
  const [pending, setPending] = useState<Pending | null>(null)
  const [notices, setNotices] = useState<Notice[]>([])
  const endRef = useRef<HTMLDivElement>(null)
  const handledRequest = useRef<number | null>(null)

  useEffect(() => {
    if (convId) localStorage.setItem(STORAGE_KEY, convId)
    else localStorage.removeItem(STORAGE_KEY)
  }, [convId])

  // Conversa salva que não existe mais (apagada, banco resetado): esquece.
  const staleConv = conversation.isError ? convId : null
  if (staleConv) setConvId(null)

  const messages = conversation.data?.messages ?? []
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages.length, pending?.status, pending?.error])

  const send = async (text?: string) => {
    const content = (text ?? input).trim()
    if (!content || pending) return
    if (text === undefined) setInput('')

    let id = convId
    if (!id) {
      id = (await createConv.mutateAsync()).id
      setConvId(id)
    }
    const temp: ChatMessage = {
      id: 'pending',
      role: 'user',
      content,
      citations: [],
      created_at: new Date().toISOString(),
    }
    setPending({ user: temp, status: 'Pensando' })

    const append = (m: ChatMessage) =>
      qc.setQueryData<ConversationDetail>(chatKeys.detail(id), (old) =>
        old ? { ...old, messages: [...old.messages, m] } : old,
      )

    try {
      await streamMessage(id, { content, active_source_id: activeSourceId }, (ev) => {
        switch (ev.type) {
          case 'user_message':
            append(ev.message)
            setPending((p) => p && { ...p, user: ev.message })
            break
          case 'status':
            setPending((p) => p && { ...p, status: ev.text })
            break
          case 'assistant_message':
            append(ev.message)
            setPending(null)
            break
          case 'error':
            setPending((p) => p && { ...p, error: ev.detail })
            break
          case 'proposal_created':
            qc.invalidateQueries({ queryKey: ['proposals', ev.note_id] })
            setNotices((n) => [
              ...n,
              { key: ev.proposal_id, kind: 'proposal', noteId: ev.note_id, title: ev.note_title },
            ])
            break
          case 'note_created':
            qc.invalidateQueries({ queryKey: ['sources'], exact: true })
            setNotices((n) => [
              ...n,
              { key: ev.note_id, kind: 'note', noteId: ev.note_id, title: ev.note_title },
            ])
            break
        }
      })
    } catch (e) {
      setPending((p) => p && { ...p, error: (e as Error).message })
    } finally {
      qc.invalidateQueries({ queryKey: chatKeys.all, exact: true })
      qc.invalidateQueries({ queryKey: chatKeys.detail(id) })
    }
  }

  // Pedido das ações do editor: envia uma vez por pedido.
  useEffect(() => {
    if (!request || handledRequest.current === request.nonce || pending) return
    handledRequest.current = request.nonce
    send(request.text)
    // send muda a cada render; só o pedido novo importa aqui.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [request?.nonce, pending])

  // A mensagem do usuário só aparece "pendente" até o servidor confirmar.
  const showPendingUser = pending && pending.user.id === 'pending'

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-1.5 border-b border-zinc-800 px-3 py-2">
        <select
          value={convId ?? ''}
          onChange={(e) => {
            setConvId(e.target.value || null)
            setNotices([])
          }}
          className="min-w-0 flex-1 truncate rounded-md border border-zinc-800 bg-zinc-900 px-2 py-1 text-xs text-zinc-200 outline-none"
        >
          <option value="">Nova conversa</option>
          {conversations.data?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.title}
            </option>
          ))}
        </select>
        <button
          onClick={() => {
            setConvId(null)
            setNotices([])
          }}
          title="Nova conversa"
          className="rounded-md px-2 py-1 text-xs text-zinc-400 hover:bg-zinc-800 hover:text-white"
        >
          +
        </button>
        {convId && (
          <button
            onClick={() => {
              if (confirm('Apagar esta conversa?'))
                deleteConv.mutate(convId, { onSuccess: () => setConvId(null) })
            }}
            title="Apagar conversa"
            className="rounded-md px-2 py-1 text-xs text-zinc-500 hover:bg-zinc-800 hover:text-red-400"
          >
            ✕
          </button>
        )}
      </div>

      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-3 py-4">
        {messages.length === 0 && !pending && (
          <p className="mt-8 text-center text-sm text-zinc-500">
            Pergunte qualquer coisa sobre suas fontes.
            <br />
            As respostas citam de onde vieram.
          </p>
        )}

        {messages.map((m) => (
          <Bubble key={m.id} message={m} onOpenCitation={onOpenCitation} />
        ))}
        {showPendingUser && <Bubble message={pending.user} onOpenCitation={onOpenCitation} />}

        {notices.map((n) => (
          <div
            key={n.key}
            className="flex items-center gap-2 rounded-md border border-violet-500/30 bg-violet-950/30 px-3 py-2 text-xs"
          >
            <span className="flex-1 text-violet-200">
              {n.kind === 'proposal' ? 'Proposta de edição em ' : 'Nota criada: '}“{n.title}”
            </span>
            <button
              onClick={() => onOpenSource(n.noteId)}
              className="rounded bg-violet-600 px-2 py-0.5 text-white hover:bg-violet-500"
            >
              {n.kind === 'proposal' ? 'Revisar' : 'Abrir'}
            </button>
            <button
              onClick={() => setNotices((all) => all.filter((x) => x.key !== n.key))}
              className="text-zinc-500 hover:text-white"
              title="Dispensar"
            >
              ✕
            </button>
          </div>
        ))}

        {pending && !pending.error && (
          <p className="animate-pulse text-xs text-violet-300">{pending.status}…</p>
        )}
        {pending?.error && (
          <div className="rounded-md border border-red-900/60 bg-red-950/40 p-2 text-xs text-red-300">
            {pending.error}
            <button onClick={() => setPending(null)} className="ml-2 underline">
              ok
            </button>
          </div>
        )}
        <div ref={endRef} />
      </div>

      <div className="border-t border-zinc-800 p-3">
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              send()
            }
          }}
          rows={3}
          disabled={!!pending && !pending.error}
          placeholder={
            activeSourceId
              ? 'Pergunte algo (o EGO sabe qual fonte está aberta)…'
              : 'Pergunte algo sobre suas fontes…'
          }
          className="w-full resize-none rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white outline-none focus:border-violet-500 disabled:opacity-50"
        />
        <p className="mt-1 text-[10px] text-zinc-600">Enter envia · Shift+Enter quebra linha</p>
      </div>
    </div>
  )
}

function Bubble({
  message,
  onOpenCitation,
}: {
  message: ChatMessage
  onOpenCitation: (c: Citation) => void
}) {
  if (message.role === 'user') {
    return (
      <div className="ml-8 rounded-lg rounded-tr-none bg-zinc-800 px-3 py-2 text-sm whitespace-pre-wrap text-white">
        {message.content}
      </div>
    )
  }
  return (
    <div className="space-y-2">
      <span className="font-mono text-[10px] tracking-widest text-violet-400">EGO</span>
      <MessageBody
        content={message.content}
        citations={message.citations}
        onOpenCitation={onOpenCitation}
      />
      {message.citations.length > 0 && (
        <div className="space-y-1 border-t border-zinc-800/80 pt-2">
          {message.citations.map((c) => (
            <button
              key={c.n}
              onClick={() => onOpenCitation(c)}
              className="flex w-full items-baseline gap-2 rounded px-1 py-0.5 text-left text-xs hover:bg-zinc-800/60"
            >
              <span className="font-semibold text-violet-300">[{c.n}]</span>
              <span className="truncate text-zinc-300">{c.source_title}</span>
              {isAnnotation(c.locator) && <AnnotationBadge />}
              <OriginBadge origin={c.source_origin} />
              <span className="shrink-0 text-zinc-500">{formatLocator(c.locator)}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
