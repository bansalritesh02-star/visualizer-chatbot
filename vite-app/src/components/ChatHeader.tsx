import type { ConnectionState } from './chatTypes'
import { ModelSelection } from './ModelSelection'
import type { ModelOption } from './ModelSelection'

type ChatHeaderProps = {
  connectionState: ConnectionState
  onConnect: () => void
  onDisconnect: () => void
  onClearChat: () => void
  selectedModel: ModelOption
  onSelectModel: (model: ModelOption) => void
  streamMode: boolean
  onStreamModeChange: (streamMode: boolean) => void
  isWaiting: boolean
}

const statusLabel: Record<ConnectionState, string> = {
  connecting: 'Connecting...',
  connected: 'Disconnect',
  disconnected: 'Connect',
}

export function ChatHeader({
  connectionState,
  onConnect,
  onDisconnect,
  onClearChat,
  selectedModel,
  onSelectModel,
  streamMode,
  onStreamModeChange,
  isWaiting,
}: ChatHeaderProps) {
  const handleConnectionClick = connectionState === 'connected' ? onDisconnect : onConnect

  return (
    <div className="chat-header">
      <span>Visualizer Chatbot</span>
      <div className="chat-header-controls">
        <ModelSelection
          selectedModel={selectedModel}
          onSelectModel={onSelectModel}
          disabled={isWaiting || (!streamMode && connectionState !== 'disconnected')}
        />
        <label className="stream-mode-toggle">
          <input
            type="checkbox"
            checked={streamMode}
            onChange={(event) => onStreamModeChange(event.target.checked)}
            disabled={isWaiting}
          />
          <span className="stream-mode-slider" aria-hidden="true" />
          <span>Stream</span>
        </label>
        <button className="clear-chat-btn" onClick={onClearChat} title="Clear chat">
          Clear
        </button>
        {streamMode ? (
          <span className="stream-status">SSE</span>
        ) : (
          <button
            className={`connection-btn ${connectionState}`}
            onClick={connectionState === 'connecting' ? undefined : handleConnectionClick}
            disabled={connectionState === 'connecting'}
          >
            {statusLabel[connectionState]}
          </button>
        )}
      </div>
    </div>
  )
}
