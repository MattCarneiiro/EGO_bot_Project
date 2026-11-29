import createClient from 'openapi-fetch'
import type { components, paths } from './schema'

/** Cliente tipado a partir do contrato OpenAPI do backend (npm run gen:api). */
export const api = createClient<paths>({ baseUrl: '' })

export type Schemas = components['schemas']
export type SourceSummary = Schemas['SourceSummary']
export type SourceDetail = Schemas['SourceDetail']
export type SearchHit = Schemas['SearchHitOut']
export type Health = Schemas['HealthOut']

/** Converte o retorno do openapi-fetch em dado ou exceção (para o TanStack Query). */
export async function unwrap<T>(
  p: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await p
  if (error !== undefined || data === undefined) {
    const detail =
      error && typeof error === 'object' && 'detail' in error ? String(error.detail) : ''
    throw new Error(detail || `HTTP ${response.status}`)
  }
  return data
}
