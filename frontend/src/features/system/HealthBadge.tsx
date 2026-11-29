import { useQuery } from '@tanstack/react-query'
import { api, unwrap } from '../../api/client'

export function HealthBadge() {
  const health = useQuery({
    queryKey: ['health'],
    queryFn: () => unwrap(api.GET('/api/health')),
    refetchInterval: 15_000,
    retry: false,
  })

  if (health.isError) {
    return <span className="text-xs text-red-400">● backend offline</span>
  }
  if (!health.data) return <span className="text-xs text-zinc-500">● conectando…</span>
  const h = health.data
  return (
    <span className="text-xs text-zinc-400" title={`EGO v${h.version}`}>
      <span className="text-emerald-400">●</span> {h.llm_provider}/{h.llm_model} · memória{' '}
      {h.memory_backend}
    </span>
  )
}
