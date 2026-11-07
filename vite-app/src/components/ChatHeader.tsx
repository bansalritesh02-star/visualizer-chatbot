import type { ConnectionState } from './chatTypes'
import { AgentSelection } from './AgentSelection'
import type { AgentOption, CodingAgent } from './AgentSelection'
import type { HealthStatus } from '../hooks/useHealthCheck'

type ChatHeaderProps = {
  connectionState: ConnectionState
  onClearChat: () => void
  onRefresh: () => void
  selectedAgent: AgentOption
  onSelectAgent: (agent: AgentOption) => void
  isWaiting: boolean
  healthStatus: HealthStatus
  codingAgent?: CodingAgent | null
}

const HEALTH_LABEL: Record<HealthStatus, string> = {
  ok: 'Server: online',
  error: 'Server: offline',
  checking: 'Server: checking…',
}

export function ChatHeader({
  onClearChat,
  onRefresh,
  selectedAgent,
  onSelectAgent,
  isWaiting,
  healthStatus,
  codingAgent = null,
}: ChatHeaderProps) {
  return (
    <div className="chat-header">
      <div className="chat-header-title">
        <button className="refresh-btn" onClick={onRefresh} title="Refresh page" aria-label="Refresh">
          ↻
        </button>
        <span>Visualizer Chatbot</span>
      </div>
      <div className="chat-header-controls">
        <span
          className={`health-dot health-dot--${healthStatus}`}
          title={HEALTH_LABEL[healthStatus]}
        />
        <AgentSelection
          selectedAgent={selectedAgent}
          onSelectAgent={onSelectAgent}
          disabled={isWaiting}
          codingAgent={codingAgent}
        />
        <button className="clear-chat-btn" onClick={onClearChat} title="Clear chat">
          Clear
        </button>
      </div>
    </div>
  )
}
