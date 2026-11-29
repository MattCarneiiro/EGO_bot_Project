import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, unwrap } from '../../api/client'
import type { Schemas } from '../../api/client'

export const sourceKeys = {
  all: ['sources'] as const,
  detail: (id: string) => ['sources', id] as const,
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
    queryFn: () => unwrap(api.GET('/api/sources/{source_id}', { params: { path: { source_id: id! } } })),
    enabled: !!id,
  })
}

export function useCreateNote() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['NoteCreate']) =>
      unwrap(api.POST('/api/notes', { body })),
    onSuccess: (note) => {
      qc.setQueryData(sourceKeys.detail(note.id), note)
      qc.invalidateQueries({ queryKey: sourceKeys.all, exact: true })
      qc.invalidateQueries({ queryKey: ['search'] })
    },
  })
}

export function useUpdateNote(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { title?: string; content?: string }) =>
      unwrap(api.PATCH('/api/notes/{source_id}', { params: { path: { source_id: id } }, body })),
    onSuccess: (note) => {
      qc.setQueryData(sourceKeys.detail(note.id), note)
      qc.invalidateQueries({ queryKey: sourceKeys.all, exact: true })
      qc.invalidateQueries({ queryKey: ['search'] })
    },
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
      qc.invalidateQueries({ queryKey: sourceKeys.all, exact: true })
      qc.invalidateQueries({ queryKey: ['search'] })
    },
  })
}
