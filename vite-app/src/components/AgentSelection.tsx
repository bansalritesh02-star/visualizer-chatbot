import { useEffect, useRef, useState } from 'react'

export const agentOptions = ['github_copilot', 'claude_sdk_agent', 'codex_sdk_agent', 'cursor_sdk_agent', 'github_copilot_cli_persistent', 'github_copilot_acp_persistent', 'claude_cli_persistent', 'codex_cli_persistent', 'cursor_cli_persistent', 'codex_acp_persistent', 'fuse_ai', 'DVT_LLMs', 'claude_agent'] as const
export type AgentOption = (typeof agentOptions)[number]

export const agentDisplayNames: Record<AgentOption, string> = {
  'github_copilot': 'SDK:Github Copilot',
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
