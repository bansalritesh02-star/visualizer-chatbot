import { useEffect, useMemo, useRef, useState } from 'react'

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

export const codingAgents = ['cursor', 'github-copilot', 'claude-code', 'codex'] as const
export type CodingAgent = (typeof codingAgents)[number]

export function isCodingAgent(value: string): value is CodingAgent {
  return (codingAgents as readonly string[]).includes(value)
}

/** Maps ``.q1atk/config.yaml`` ``coding_agent`` to the CLI (default) + SDK (+ ACP when present). */
export const codingAgentToOptions: Record<
  CodingAgent,
  { cli: AgentOption; sdk: AgentOption; others?: AgentOption[] }
> = {
  cursor: { cli: 'cursor_cli_persistent', sdk: 'cursor_sdk_agent' },
  'github-copilot': {
    cli: 'github_copilot_cli_persistent',
    sdk: 'github_copilot',
    others: ['github_copilot_acp_persistent'],
  },
  'claude-code': { cli: 'claude_cli_persistent', sdk: 'claude_sdk_agent' },
  codex: {
    cli: 'codex_cli_persistent',
    sdk: 'codex_sdk_agent',
    others: ['codex_acp_persistent'],
  },
}

export const DEFAULT_AGENT: AgentOption = 'github_copilot'

type AgentGroup = {
  label: string
  agents: AgentOption[]
}

const defaultAgentGroups: AgentGroup[] = [
  { label: 'SDK based', agents: ['github_copilot', 'claude_sdk_agent', 'codex_sdk_agent', 'cursor_sdk_agent'] },
  { label: 'CLI based', agents: ['github_copilot_cli_persistent', 'claude_cli_persistent', 'codex_cli_persistent', 'cursor_cli_persistent'] },
  { label: 'Others', agents: ['github_copilot_acp_persistent', 'codex_acp_persistent'] },
]

export function agentGroupsForCodingAgent(
  codingAgent: CodingAgent | null | undefined,
): AgentGroup[] {
  if (!codingAgent) {
    return defaultAgentGroups
  }
  const { cli, sdk, others } = codingAgentToOptions[codingAgent]
  // CLI first: it is the preferred / default choice when q1atk pins a provider.
  const groups: AgentGroup[] = [
    { label: 'CLI based', agents: [cli] },
    { label: 'SDK based', agents: [sdk] },
  ]
  if (others && others.length > 0) {
    groups.push({ label: 'Others', agents: others })
  }
  return groups
}

export function defaultAgentForCodingAgent(
  codingAgent: CodingAgent | null | undefined,
): AgentOption {
  if (!codingAgent) {
    return DEFAULT_AGENT
  }
  return codingAgentToOptions[codingAgent].cli
}

type AgentSelectionProps = {
  selectedAgent: AgentOption
  onSelectAgent: (agent: AgentOption) => void
  disabled?: boolean
  /** From ``.q1atk/config.yaml``; ``null``/``undefined`` keeps the full dropdown. */
  codingAgent?: CodingAgent | null
}

export function AgentSelection({
  selectedAgent,
  onSelectAgent,
  disabled = false,
  codingAgent = null,
}: AgentSelectionProps) {
  const [isOpen, setIsOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)
  const groups = useMemo(
    () => agentGroupsForCodingAgent(codingAgent),
    [codingAgent],
  )

  useEffect(() => {
    const flat = groups.flatMap((group) =>
      group.agents.map((agent) => `${group.label}/${agentDisplayNames[agent]}`),
    )
    console.info(
      `[agent-prefs/vite] AgentSelection codingAgent=${JSON.stringify(codingAgent)} ` +
        `selected=${selectedAgent} options=[${flat.join(', ')}]`,
    )
  }, [codingAgent, groups, selectedAgent])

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
          {groups.map((group, groupIndex) => (
            <div key={`group-${groupIndex}`}>
              <div className="agent-selection-header">{group.label}</div>
              {group.agents.map((agent) => (
                <button key={agent} type="button" className="agent-selection-option" onClick={() => handleSelect(agent)}>
                  {agentDisplayNames[agent]}
                </button>
              ))}
              {groupIndex < groups.length - 1 && <div className="agent-selection-divider" />}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}
