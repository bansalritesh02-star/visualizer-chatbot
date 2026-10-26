import { useEffect, useRef, useState } from 'react'
import type { AgentOption } from '../runtime/types'

export const agentDisplayNames: Record<AgentOption, string> = {
  'github_copilot': 'SDK: Github Copilot',
  'github_copilot_cli_persistent': 'CLI: Github Copilot',
  'github_copilot_acp_persistent': 'Copilot-CLI-II',
  'claude_cli_persistent': 'CLI: Claude Code',
  'codex_cli_persistent': 'CLI: Codex',
  'cursor_cli_persistent': 'CLI: Cursor',
  'codex_acp_persistent': 'Codex-CLI-II',
  'claude_sdk_agent': 'SDK: Claude Code',
  'codex_sdk_agent': 'SDK: Codex',
  'cursor_sdk_agent': 'SDK: Cursor',
  'claude_agent': 'Claude LLM',
  'fuse_ai': 'FUSE LLM',
  'DVT_LLMs': 'DVT LLM',
}

export function agentDisplayName(agent: string): string {
  return agentDisplayNames[agent as AgentOption] ?? agent
}

type AgentGroup = {
  label: string
  agents: AgentOption[]
}

const agentGroups: AgentGroup[] = [
  { label: 'SDK based', agents: ['github_copilot', 'claude_sdk_agent', 'codex_sdk_agent', 'cursor_sdk_agent'] },
  { label: 'CLI based', agents: ['github_copilot_cli_persistent', 'claude_cli_persistent', 'codex_cli_persistent', 'cursor_cli_persistent'] },
  { label: 'Others', agents: ['github_copilot_acp_persistent', 'codex_acp_persistent'] },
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
