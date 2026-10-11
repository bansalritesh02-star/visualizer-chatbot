import { useEffect, useRef, useState } from 'react'

export const agentOptions = ['github copilot', 'claude sdk agent', 'codex sdk agent', 'github copilot cli persistent', 'claude cli persistent', 'codex cli persistent', 'github copilot cli', 'fuse ai', 'DVT LLMs', 'claude agent'] as const
export type AgentOption = (typeof agentOptions)[number]

export const agentDisplayNames: Record<AgentOption, string> = {
  'github copilot': 'SDK:Github Copilot',
  'github copilot cli persistent': 'CLI: Github Copilot',
  'github copilot cli': 'Github Copilot CLI - OneShot',
  'claude cli persistent': 'CLI: Claude Code',
  'codex cli persistent': 'CLI: Codex',
  'claude sdk agent': 'SDK: Claude Code',
  'codex sdk agent': 'SDK: Codex',
  'claude agent': 'Claude LLM',
  'fuse ai': 'FUSE LLM',
  'DVT LLMs': 'DVT LLM',
}

export function agentDisplayName(agent: string): string {
  return agentDisplayNames[agent as AgentOption] ?? agent
}

type AgentGroup = {
  label: string
  agents: AgentOption[]
}

const agentGroups: AgentGroup[] = [
  { label: 'SDK based', agents: ['github copilot', 'claude sdk agent', 'codex sdk agent'] },
  { label: 'CLI based', agents: ['github copilot cli persistent', 'claude cli persistent', 'codex cli persistent'] },
]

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
        {agentDisplayNames[selectedAgent]}
      </button>
      {isOpen ? (
        <div className="agent-selection-popup">
          {agentGroups.map((group, groupIndex) => (
            <div key={`group-${groupIndex}`}>
              <div className="agent-selection-header">{group.label}</div>
              {group.agents.map((agent) => (
                <button key={agent} type="button" className="agent-selection-option" onClick={() => handleSelect(agent)}>
                  {agentDisplayNames[agent]}
                </button>
              ))}
              {groupIndex < agentGroups.length - 1 && <div className="agent-selection-divider" />}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}
