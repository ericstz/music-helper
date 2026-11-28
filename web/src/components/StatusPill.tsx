import { Cpu, Piano, WifiOff } from 'lucide-react'
import { useEffect, useRef } from 'react'
import useSWR, { useSWRConfig } from 'swr'
import { fetcher, type Health } from '../api'

/** Whether the PC server answers; polled so it turns green once the PC is switched on. */
export function StatusPill() {
  const { data, error } = useSWR<Health>('/api/health', fetcher, {
    refreshInterval: 5000,
    // SWR stops interval polling while in error and backs off: keep asking every 5 s instead
    onErrorRetry: (_error, _key, _config, revalidate, { retryCount }) => {
      setTimeout(() => void revalidate({ retryCount }), 5000)
    },
  })
  const online = !!data && !error
  const { mutate } = useSWRConfig()
  const wasOffline = useRef(false)
  useEffect(() => {
    // the PC is back: reload what failed meanwhile (the library, a song) without waiting for retries
    if (online && wasOffline.current) void mutate((key) => key !== '/api/health')
    wasOffline.current = !online && error !== undefined
  }, [online, error, mutate])
  if (error || !data) {
    return (
      <span className="inline-flex items-center gap-2 rounded-full border border-danger/40 bg-danger/10 px-3 py-1 text-sm text-danger">
        <WifiOff size={16} aria-hidden /> {error ? 'PC offline' : 'Connecting…'}
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-accent/40 bg-accent/10 px-3 py-1 text-sm text-accent">
      <Cpu size={16} aria-hidden />
      {data.gpu ? data.gpu.replace(/^NVIDIA GeForce /, '') : 'CPU'}
      {data.pending_jobs > 0 && <span className="text-muted">· {data.pending_jobs} in progress</span>}
      {data.keyboard?.state === 'connected' && <Piano size={16} aria-label={`${data.keyboard.port} connected`} />}
    </span>
  )
}
