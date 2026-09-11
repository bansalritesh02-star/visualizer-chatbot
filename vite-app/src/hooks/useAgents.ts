import { useCallback, useState } from 'react'

export type AgentProfile = {
  slug: string
  name: string
  description: string
  tools: string[]
  mcp_servers: string[]
}

type UseAgentsResult = {
  agents: AgentProfile[]
  isLoading: boolean
  error: string | null
  fetchAgents: (agentName: string) => Promise<void>
}

const FETCH_TIMEOUT_MS = 10_000

export function useAgents(): UseAgentsResult {
  const [agents, setAgents] = useState<AgentProfile[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const fetchAgents = useCallback(async (agentName: string) => {
    setIsLoading(true)
    setError(null)
    setAgents([])

    const controller = new AbortController()
    const timeoutId = window.setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS)

    try {
      const response = await fetch(
        `/agents?agent_name=${encodeURIComponent(agentName)}`,
        { signal: controller.signal },
      )
      if (!response.ok) {
        throw new Error(`Server returned ${response.status}`)
      }
      const data = (await response.json()) as AgentProfile[] | { error: string }

      if ('error' in data) {
        setError(data.error)
      } else {
        setAgents(data)
      }
    } catch (err) {
      if (controller.signal.aborted) {
        setError('Agent list request timed out.')
      } else {
        setError(err instanceof Error ? err.message : 'Failed to fetch agents')
      }
    } finally {
      window.clearTimeout(timeoutId)
      setIsLoading(false)
    }
  }, [])

  return { agents, isLoading, error, fetchAgents }
}
