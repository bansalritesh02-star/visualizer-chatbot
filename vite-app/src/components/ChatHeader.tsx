import type { ConnectionState } from './chatTypes'
import { AgentSelection } from './AgentSelection'
import type { AgentOption } from './AgentSelection'
import type { HealthStatus } from '../hooks/useHealthCheck'

type ChatHeaderProps = {
  connectionState: ConnectionState
  onClearChat: () => void
  selectedAgent: AgentOption
  onSelectAgent: (agent: AgentOption) => void
  isWaiting: boolean
  healthStatus: HealthStatus
}

const HEALTH_LABEL: Record<HealthStatus, string> = {
  ok: 'Server: online',
  error: 'Server: offline',
  checking: 'Server: checking…',
}

export function ChatHeader({
  onClearChat,
  selectedAgent,
  onSelectAgent,
  isWaiting,
  healthStatus,
}: ChatHeaderProps) {
  return (
    <div className="chat-header">
      <span>Visualizer Chatbot</span>
      <div className="chat-header-controls">
        <span
          className={`health-dot health-dot--${healthStatus}`}
          title={HEALTH_LABEL[healthStatus]}
        />
        <AgentSelection
          selectedAgent={selectedAgent}
          onSelectAgent={onSelectAgent}
          disabled={isWaiting}
        />
        <button className="clear-chat-btn" onClick={onClearChat} title="Clear chat">
          Clear
        </button>
      </div>
    </div>
  )
}
