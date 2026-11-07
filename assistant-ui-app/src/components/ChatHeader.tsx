import type { HealthStatus } from '@/hooks/useHealthCheck'
import { AgentSelection, type CodingAgent } from '@/components/AgentSelection'
import type { AgentOption } from '@/runtime/types'

type ChatHeaderProps = {
  selectedAgent: AgentOption
  onSelectAgent: (agent: AgentOption) => void
  onClearChat: () => void
  isWaiting: boolean
  healthStatus: HealthStatus
  codingAgent?: CodingAgent | null
}

export function ChatHeader({
  selectedAgent,
  onSelectAgent,
  onClearChat,
  isWaiting,
  healthStatus,
  codingAgent = null,
}: ChatHeaderProps) {
  return (
    <header className="aui-header">
      <div className="aui-header-left">
        <span
          className="aui-health-dot"
          data-status={healthStatus}
          title={`Server: ${healthStatus}`}
        />
        <h1 className="aui-header-title">Visualizer Chat (assistant-ui)</h1>
      </div>
      <div className="aui-header-right">
        <AgentSelection
          selectedAgent={selectedAgent}
          onSelectAgent={onSelectAgent}
          disabled={isWaiting}
          codingAgent={codingAgent}
        />
        <button
          type="button"
          className="aui-header-btn"
          onClick={onClearChat}
          disabled={isWaiting}
        >
          Clear
        </button>
      </div>
    </header>
  )
}
