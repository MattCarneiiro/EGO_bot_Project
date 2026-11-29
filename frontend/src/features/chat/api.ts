import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, unwrap } from '../../api/client'
import type { Schemas } from '../../api/client'

export type ChatMessage = Schemas['MessageOut']
export type Citation = Schemas['Citation']
export type Conversation = Schemas['ConversationOut']
export type ConversationDetail = Schemas['ConversationDetail']

/** Eventos do stream SSE de POST /api/conversations/{id}/messages. */
export type ChatEvent =
  | { type: 'user_message'; message: ChatMessage }
  | { type: 'status'; text: string }
  | { type: 'assistant_message'; message: ChatMessage }
  | { type: 'error'; detail: string }
  | { type: 'proposal_created'; proposal_id: string; note_id: string; note_title: string }
  | { type: 'note_created'; note_id: string; note_title: string }

export const chatKeys = {
  all: ['conversations'] as const,
  detail: (id: string) => ['conversations', id] as const,
}

export function useConversations() {
  return useQuery({
    queryKey: chatKeys.all,
    queryFn: () => unwrap(api.GET('/api/conversations')),
  })
}

export function useConversation(id: string | null) {
  return useQuery({
    queryKey: chatKeys.detail(id ?? ''),
    queryFn: () =>
      unwrap(api.GET('/api/conversations/{conv_id}', { params: { path: { conv_id: id! } } })),
    enabled: !!id,
  })
}

export function useCreateConversation() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => unwrap(api.POST('/api/conversations', { body: {} })),
    onSuccess: () => qc.invalidateQueries({ queryKey: chatKeys.all, exact: true }),
  })
}

export function useDeleteConversation() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => {
      const { response } = await api.DELETE('/api/conversations/{conv_id}', {
        params: { path: { conv_id: id } },
      })
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      return id
    },
    onSuccess: (id) => {
      qc.removeQueries({ queryKey: chatKeys.detail(id) })
      qc.invalidateQueries({ queryKey: chatKeys.all, exact: true })
    },
  })
}

/** Envia uma mensagem e repassa cada evento SSE para `onEvent`. */
export async function streamMessage(
  convId: string,
  body: { content: string; active_source_id?: string | null },
  onEvent: (ev: ChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`/api/conversations/${convId}/messages`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  if (!res.ok || !res.body) {
    const detail = await res.json().then((b) => b.detail).catch(() => null)
    throw new Error(detail ?? `HTTP ${res.status}`)
  }

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value
    // Eventos SSE são separados por linha em branco.
    let sep: number
    while ((sep = buffer.indexOf('\n\n')) !== -1) {
      const block = buffer.slice(0, sep)
      buffer = buffer.slice(sep + 2)
      const data = block
        .split('\n')
        .filter((l) => l.startsWith('data: '))
        .map((l) => l.slice(6))
        .join('\n')
      if (data) onEvent(JSON.parse(data) as ChatEvent)
    }
  }
}
