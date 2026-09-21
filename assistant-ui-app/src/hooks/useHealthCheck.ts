import { useEffect, useState } from 'react'

export type HealthStatus = 'ok' | 'error' | 'checking'

/** Polls /health and returns the current server status. */
export function useHealthCheck(intervalMs = 5000): HealthStatus {
  const [status, setStatus] = useState<HealthStatus>('checking')

  useEffect(() => {
    let cancelled = false
    let checkCount = 0
    const initialCheckCount = 20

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

    void check()
    checkCount += 1

    const checkAndScheduleNext = () => {
      if (cancelled) return
      void check()
      checkCount += 1
      const delay = checkCount <= initialCheckCount ? 100 : intervalMs
      setTimeout(checkAndScheduleNext, delay)
    }

    const id = setTimeout(checkAndScheduleNext, 100)
    return () => {
      cancelled = true
      clearTimeout(id)
    }
  }, [intervalMs])

  return status
}
