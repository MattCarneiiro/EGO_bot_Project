import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { QueryClient } from '@tanstack/react-query'
import { api, unwrap } from '../../api/client'
import type { Schemas, SourceDetail } from '../../api/client'

export const sourceKeys = {
  all: ['sources'] as const,
  detail: (id: string) => ['sources', id] as const,
}

export const sourceFileUrl = (id: string) => `/api/sources/${id}/file`

/** Depois de qualquer mudança: atualiza a fonte em cache, a lista e a busca. */
function afterChange(qc: QueryClient, src?: SourceDetail) {
  if (src) qc.setQueryData(sourceKeys.detail(src.id), src)
  qc.invalidateQueries({ queryKey: sourceKeys.all, exact: true })
  qc.invalidateQueries({ queryKey: ['search'] })
}

export function useSources() {
  return useQuery({
    queryKey: sourceKeys.all,
    queryFn: () => unwrap(api.GET('/api/sources')),
  })
}

export function useSource(id: string | null) {
  return useQuery({
    queryKey: sourceKeys.detail(id ?? ''),
    queryFn: () =>
      unwrap(api.GET('/api/sources/{source_id}', { params: { path: { source_id: id! } } })),
    enabled: !!id,
  })
}

export function useCreateNote() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['NoteCreate']) => unwrap(api.POST('/api/notes', { body })),
    onSuccess: (src) => afterChange(qc, src),
  })
}

export function useUpdateNote(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { title?: string; content?: string }) =>
      unwrap(api.PATCH('/api/notes/{source_id}', { params: { path: { source_id: id } }, body })),
    onSuccess: (src) => afterChange(qc, src),
  })
}

export function useRenameSource(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (title: string) =>
      unwrap(
        api.PATCH('/api/sources/{source_id}', {
          params: { path: { source_id: id } },
          body: { title },
        }),
      ),
    onSuccess: (src) => afterChange(qc, src),
  })
}

export type SourceOrigin = Schemas['SourceOrigin']

/** Marca uma nota como sua ou como derivada (gerada pelo EGO): muda a prioridade na busca. */
export function useSetOrigin(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (origin: SourceOrigin) =>
      unwrap(
        api.PATCH('/api/sources/{source_id}', {
          params: { path: { source_id: id } },
          body: { origin },
        }),
      ),
    onSuccess: (src) => afterChange(qc, src),
  })
}

export function useUploadPdf() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (file: File): Promise<SourceDetail> => {
      const form = new FormData()
      form.append('file', file)
      // Multipart vai com fetch direto: o openapi-fetch serializa JSON por padrão.
      const res = await fetch('/api/sources/pdf', { method: 'POST', body: form })
      const body = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error(body.detail ?? `HTTP ${res.status}`)
      return body as SourceDetail
    },
    onSuccess: (src) => afterChange(qc, src),
  })
}

export function useDeleteSource() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => {
      const { error, response } = await api.DELETE('/api/sources/{source_id}', {
        params: { path: { source_id: id } },
      })
      if (error !== undefined || !response.ok) throw new Error(`HTTP ${response.status}`)
      return id
    },
    onSuccess: (id) => {
      qc.removeQueries({ queryKey: sourceKeys.detail(id) })
      afterChange(qc)
    },
  })
}
