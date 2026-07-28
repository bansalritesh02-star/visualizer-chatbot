import { useCallback, useState } from 'react'

export type ModelEntry = {
  id: string
  name: string
}

type UseModelsResult = {
  models: ModelEntry[]
  isLoading: boolean
  error: string | null
  fetchModels: (agentType: string) => Promise<void>
}

const FETCH_TIMEOUT_MS = 10_000  // 10 seconds

/**
 * Lazy hook for fetching the model list for a given agent type.
 *
 * Does NOT fetch on mount. Call `fetchModels(agentType)` explicitly —
 * typically inside the agent-selection handler — to load the list for
 * the chosen agent. The server endpoint is `GET /models?agent=<agentType>`.
 *
 * If the server does not respond within FETCH_TIMEOUT_MS the request is
 * aborted, `isLoading` is set to false, and `error` is set so the caller
 * can unblock the UI.
 */
export function useModels(): UseModelsResult {
  const [models, setModels] = useState<ModelEntry[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const fetchModels = useCallback(async (agentType: string) => {
    setIsLoading(true)
    setError(null)
    setModels([])

    const controller = new AbortController()
    const timeoutId = window.setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS)

    try {
      const response = await fetch(
        `/models?agent=${encodeURIComponent(agentType)}`,
        { signal: controller.signal },
      )
      if (!response.ok) {
        throw new Error(`Server returned ${response.status}`)
      }
      const data = (await response.json()) as ModelEntry[] | { error: string }

      if ('error' in data) {
        setError(data.error)
      } else {
        setModels(data)
      }
    } catch (err) {
      if (controller.signal.aborted) {
        setError('Model list request timed out. Please try selecting the agent again.')
      } else {
        setError(err instanceof Error ? err.message : 'Failed to fetch models')
      }
    } finally {
      window.clearTimeout(timeoutId)
      setIsLoading(false)
    }
  }, [])

  return { models, isLoading, error, fetchModels }
}
