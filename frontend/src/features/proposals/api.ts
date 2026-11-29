import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, unwrap } from '../../api/client'
import type { Schemas } from '../../api/client'
import { sourceKeys } from '../sources/api'

export type Proposal = Schemas['ProposalOut']

export const proposalKeys = {
  all: ['proposals'] as const,
  forNote: (noteId: string) => ['proposals', noteId] as const,
}

export function useProposals(noteId: string) {
  return useQuery({
    queryKey: proposalKeys.forNote(noteId),
    queryFn: () =>
      unwrap(api.GET('/api/notes/{note_id}/proposals', { params: { path: { note_id: noteId } } })),
  })
}

export function useAcceptProposal(noteId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(
        api.POST('/api/proposals/{proposal_id}/accept', { params: { path: { proposal_id: id } } }),
      ),
    onSuccess: (note) => {
      qc.setQueryData(sourceKeys.detail(note.id), note)
      qc.invalidateQueries({ queryKey: proposalKeys.forNote(noteId) })
      qc.invalidateQueries({ queryKey: sourceKeys.all, exact: true })
      qc.invalidateQueries({ queryKey: ['search'] })
    },
    // Conflito (a nota mudou): recarrega para mostrar o estado atual.
    onError: () => qc.invalidateQueries({ queryKey: proposalKeys.forNote(noteId) }),
  })
}

export function useRejectProposal(noteId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => {
      const { response } = await api.POST('/api/proposals/{proposal_id}/reject', {
        params: { path: { proposal_id: id } },
      })
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
    },
    onSettled: () => qc.invalidateQueries({ queryKey: proposalKeys.forNote(noteId) }),
  })
}
