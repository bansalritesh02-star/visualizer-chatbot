import { useEffect, useState } from 'react'

export type HealthStatus = 'ok' | 'error' | 'checking'

/** Polls /health every `intervalMs` ms and returns the current server status. */
export function useHealthCheck(intervalMs = 5000): HealthStatus {
  const [status, setStatus] = useState<HealthStatus>('checking')

  useEffect(() => {
    let cancelled = false

    async function check() {
      try {
        const res = await fetch('/health', { method: 'GET' })
        if (!cancelled) {
          setStatus(res.ok ? 'ok' : 'error')
        }
      } catch {
        if (!cancelled) setStatus('error')
      }
    }

    check()
    const id = setInterval(check, intervalMs)
    return () => {
      cancelled = true
      clearInterval(id)
    }
  }, [intervalMs])

  return status
}
