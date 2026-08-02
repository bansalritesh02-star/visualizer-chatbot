import type { ConnectionState } from './chatTypes'
import { AgentSelection } from './AgentSelection'
import type { AgentOption } from './AgentSelection'
import type { HealthStatus } from '../hooks/useHealthCheck'

type ChatHeaderProps = {
  connectionState: ConnectionState
  onClearChat: () => void
  onRefresh: () => void
  selectedAgent: AgentOption
  onSelectAgent: (agent: AgentOption) => void
  isWaiting: boolean
  healthStatus: HealthStatus
  theme: 'light' | 'dark'
  onToggleTheme: () => void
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
  theme,
  onToggleTheme,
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
        />
        <button className="clear-chat-btn" onClick={onClearChat} title="Clear chat">
          Clear
        </button>
        <button className="theme-toggle-btn" onClick={onToggleTheme} title={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}>
          {theme === 'light' ? '🌙' : '☀️'}
        </button>
      </div>
    </div>
  )
}
