import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { QueryClient } from '@tanstack/react-query'
import { api, unwrap } from '../../api/client'
import type { Schemas } from '../../api/client'
import { sourceKeys } from '../sources/api'

export type Annotation = Schemas['AnnotationOut']
export type AnnotationColor = Annotation['color']

export const ANNOTATION_COLORS: { value: AnnotationColor; label: string }[] = [
  { value: 'yellow', label: 'Amarelo' },
  { value: 'green', label: 'Verde' },
  { value: 'blue', label: 'Azul' },
  { value: 'pink', label: 'Rosa' },
]

export const annotationKeys = {
  forSource: (sourceId: string) => ['annotations', sourceId] as const,
}

function afterChange(qc: QueryClient, sourceId: string) {
  qc.invalidateQueries({ queryKey: annotationKeys.forSource(sourceId) })
  qc.invalidateQueries({ queryKey: ['search'] })
}

export function useAnnotations(sourceId: string) {
  return useQuery({
    queryKey: annotationKeys.forSource(sourceId),
    queryFn: () =>
      unwrap(
        api.GET('/api/sources/{source_id}/annotations', {
          params: { path: { source_id: sourceId } },
        }),
      ),
  })
}

export function useCreateAnnotation(sourceId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['AnnotationCreate']) =>
      unwrap(
        api.POST('/api/sources/{source_id}/annotations', {
          params: { path: { source_id: sourceId } },
          body,
        }),
      ),
    onSuccess: () => afterChange(qc, sourceId),
  })
}

export function useUpdateAnnotation(sourceId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string } & Schemas['AnnotationUpdate']) =>
      unwrap(
        api.PATCH('/api/annotations/{annotation_id}', {
          params: { path: { annotation_id: id } },
          body,
        }),
      ),
    onSuccess: () => afterChange(qc, sourceId),
  })
}

export function useDeleteAnnotation(sourceId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => {
      const { response } = await api.DELETE('/api/annotations/{annotation_id}', {
        params: { path: { annotation_id: id } },
      })
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
    },
    onSuccess: () => afterChange(qc, sourceId),
  })
}

export function useExportAnnotations(sourceId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () =>
      unwrap(
        api.POST('/api/sources/{source_id}/annotations/export', {
          params: { path: { source_id: sourceId } },
        }),
      ),
    onSuccess: (note) => {
      qc.setQueryData(sourceKeys.detail(note.id), note)
      qc.invalidateQueries({ queryKey: sourceKeys.all, exact: true })
      qc.invalidateQueries({ queryKey: ['search'] })
    },
  })
}
