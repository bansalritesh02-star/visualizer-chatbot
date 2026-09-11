import { useEffect, useRef, useState } from 'react'
import type { AgentProfile } from '../hooks/useAgents'

type CustomAgentSelectionProps = {
  agents: AgentProfile[]
  selectedCustomAgent: string | null
  onSelectCustomAgent: (slug: string | null) => void
  isLoading: boolean
  disabled?: boolean
  locked?: boolean
}

export function CustomAgentSelection({
  agents,
  selectedCustomAgent,
  onSelectCustomAgent,
  isLoading,
  disabled = false,
  locked = false,
}: CustomAgentSelectionProps) {
  const [isOpen, setIsOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handleOutsideClick = (event: MouseEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }
    document.addEventListener('mousedown', handleOutsideClick)
    return () => document.removeEventListener('mousedown', handleOutsideClick)
  }, [])

  useEffect(() => {
    if (disabled || locked) {
      setIsOpen(false)
    }
  }, [disabled, locked])

  const handleSelect = (slug: string | null) => {
    onSelectCustomAgent(slug)
    setIsOpen(false)
  }

  const displayLabel = isLoading
    ? 'Loading…'
    : selectedCustomAgent
      ? agents.find((a) => a.slug === selectedCustomAgent)?.name ?? selectedCustomAgent
      : 'Agent'

  return (
    <div ref={containerRef} className="agent-selection custom-agent-selection">
      <button
        type="button"
        className={`agent-selection-trigger${locked ? ' agent-selection-trigger--locked' : ''}`}
        onClick={() => !locked && setIsOpen((prev) => !prev)}
        disabled={disabled || isLoading}
        title={locked ? 'Agent is locked for this conversation. Clear chat to change.' : 'Select a custom agent profile'}
      >
        {locked && <span className="lock-icon">&#x1F512;</span>}
        {displayLabel}
      </button>
      {isOpen ? (
        <div className="agent-selection-popup">
          <button
            type="button"
            className={`agent-selection-option${selectedCustomAgent === null ? ' agent-selection-option--active' : ''}`}
            onClick={() => handleSelect(null)}
          >
            Agent (default)
          </button>
          <div className="agent-selection-divider" />
          {agents.length === 0 ? (
            <div className="agent-selection-header">No agents found</div>
          ) : (
            agents.map((agent) => (
              <button
                key={agent.slug}
                type="button"
                className={`agent-selection-option${selectedCustomAgent === agent.slug ? ' agent-selection-option--active' : ''}`}
                onClick={() => handleSelect(agent.slug)}
                title={agent.description}
              >
                {agent.name}
              </button>
            ))
          )}
        </div>
      ) : null}
    </div>
  )
}
