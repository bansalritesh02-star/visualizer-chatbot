import { useEffect, useRef, useState } from 'react'
import type { AgentOption } from '../runtime/types'

export const agentDisplayNames: Record<AgentOption, string> = {
  'github copilot': 'SDK: Github Copilot',
  'github copilot cli persistent': 'CLI: Github Copilot',
  'github copilot cli': 'Github Copilot - OneShot',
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
    <div ref={containerRef} className="aui-agent-wrap">
      <button
        type="button"
        className="aui-agent-trigger"
        onClick={() => setIsOpen((prev) => !prev)}
        disabled={disabled}
      >
        {agentDisplayNames[selectedAgent]}
      </button>
      {isOpen ? (
        <div className="aui-agent-popup">
          {agentGroups.map((group, groupIndex) => (
            <div key={`group-${groupIndex}`}>
              <div className="aui-agent-group-label">{group.label}</div>
              {group.agents.map((agent) => (
                <button
                  key={agent}
                  type="button"
                  className="aui-agent-option"
                  onClick={() => handleSelect(agent)}
                >
                  {agentDisplayNames[agent]}
                </button>
              ))}
              {groupIndex < agentGroups.length - 1 && <div className="aui-agent-divider" />}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}
