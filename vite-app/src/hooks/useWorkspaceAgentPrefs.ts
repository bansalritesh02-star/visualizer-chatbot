import { useEffect, useState } from 'react'
import {
  type CodingAgent,
  isCodingAgent,
} from '../components/AgentSelection'

type WorkspaceAgentPrefs = {
  /** ``undefined`` while loading; ``null`` when unrestricted. */
  codingAgent: CodingAgent | null | undefined
}

const LOG_PREFIX = '[agent-prefs/vite]'

function parseCodingAgent(raw: unknown): CodingAgent | null {
  return typeof raw === 'string' && isCodingAgent(raw) ? raw : null
}

async function fetchCodingAgent(signal: AbortSignal): Promise<CodingAgent | null> {
  // Prefer /api/... (matches /api/chat; Vite proxies /api on aui; Qt-safe).
  // Fall back to /health, which the UI already polls successfully.
  const urls = ['/api/agent-prefs', '/health'] as const

  let lastError: unknown = null
  for (const url of urls) {
    try {
      console.info(`${LOG_PREFIX} fetching ${url} …`)
      const response = await fetch(url, { method: 'GET', signal })
      const contentType = response.headers.get('content-type') || ''
      console.info(
        `${LOG_PREFIX} ${url} status=${response.status} content-type=${contentType}`,
      )
      if (!response.ok) {
        throw new Error(`Server returned ${response.status}`)
      }
      if (!contentType.includes('application/json')) {
        const preview = (await response.text()).slice(0, 120)
        throw new Error(`Expected JSON from ${url}, got ${contentType}: ${preview}`)
      }
      const data = (await response.json()) as { coding_agent?: unknown }
      const resolved = parseCodingAgent(data.coding_agent)
      console.info(
        `${LOG_PREFIX} ${url} payload=`,
        data,
        `→ codingAgent=${JSON.stringify(resolved)} (null keeps full dropdown)`,
      )
      return resolved
    } catch (err) {
      if (signal.aborted) {
        throw err
      }
      lastError = err
      console.warn(`${LOG_PREFIX} ${url} failed:`, err)
    }
  }
  throw lastError instanceof Error
    ? lastError
    : new Error('All agent-prefs endpoints failed')
}

/**
 * Reads ``coding_agent`` from the design workspace via ``/api/agent-prefs``
 * (backed by ``.q1atk/config.yaml``), with ``/health`` as a fallback.
 */
export function useWorkspaceAgentPrefs(): WorkspaceAgentPrefs {
  const [codingAgent, setCodingAgent] = useState<CodingAgent | null | undefined>(
    undefined,
  )

  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    let attempt = 0
    const maxAttempts = 15

    const run = async () => {
      while (!cancelled && attempt < maxAttempts) {
        attempt += 1
        try {
          const resolved = await fetchCodingAgent(controller.signal)
          if (!cancelled) {
            setCodingAgent(resolved)
          }
          return
        } catch (err) {
          if (cancelled || controller.signal.aborted) {
            return
          }
          console.warn(
            `${LOG_PREFIX} attempt ${attempt}/${maxAttempts} failed:`,
            err,
          )
          await new Promise((resolve) => setTimeout(resolve, 200))
        }
      }
      if (!cancelled) {
        console.warn(
          `${LOG_PREFIX} giving up after ${maxAttempts} attempts; full dropdown`,
        )
        setCodingAgent(null)
      }
    }

    void run()

    return () => {
      cancelled = true
      controller.abort()
    }
  }, [])

  return { codingAgent }
}
