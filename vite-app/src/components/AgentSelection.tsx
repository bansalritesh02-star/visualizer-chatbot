import { useEffect, useRef, useState } from 'react'

export const agentOptions = ['github copilot', 'github copilot cli', 'github copilot cli persistent', 'DVT LLMs', 'claude agent', 'claude sdk agent', 'claude cli persistent', 'fuse ai'] as const
export type AgentOption = (typeof agentOptions)[number]

type AgentSelectionProps = {
  selectedAgent: AgentOption
  onSelectAgent: (agent: AgentOption) => void
  disabled?: boolean
}

export function AgentSelection({ selectedAgent, onSelectAgent, disabled = false }: AgentSelectionProps) {
  const [isOpen, setIsOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handleOutsideClick = (event: MouseEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }

    document.addEventListener('mousedown', handleOutsideClick)
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick)
    }
  }, [])

  useEffect(() => {
    if (disabled) {
      setIsOpen(false)
    }
  }, [disabled])

  const handleSelect = (agent: AgentOption) => {
    onSelectAgent(agent)
    setIsOpen(false)
  }

  return (
    <div ref={containerRef} className="agent-selection">
      <button
        type="button"
        className="agent-selection-trigger"
        onClick={() => setIsOpen((prev) => !prev)}
        disabled={disabled}
      >
        {selectedAgent}
      </button>
      {isOpen ? (
        <div className="agent-selection-popup">
          {agentOptions.map((agent) => (
            <button key={agent} type="button" className="agent-selection-option" onClick={() => handleSelect(agent)}>
              {agent}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  )
}
