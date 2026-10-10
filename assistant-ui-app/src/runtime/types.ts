export type AgentOption =
  | 'github copilot'
  | 'claude sdk agent'
  | 'codex sdk agent'
  | 'github copilot cli persistent'
  | 'claude cli persistent'
  | 'codex cli persistent'
  | 'github copilot cli'
  | 'fuse ai'
  | 'DVT LLMs'
  | 'claude agent'

export const agentOptions = [
  'github copilot',
  'claude sdk agent',
  'codex sdk agent',
  'github copilot cli persistent',
  'claude cli persistent',
  'codex cli persistent',
  'github copilot cli',
  'fuse ai',
  'DVT LLMs',
  'claude agent',
] as const satisfies readonly AgentOption[]

export type ToolStatus = 'pending' | 'running' | 'completed' | 'error' | 'failed'

export type PermissionRequestPayload = {
  request_id: string
  kind: string
  intention?: string
  fullCommandText?: string
  commands?: { identifier: string; readOnly: boolean }[]
  warning?: string
  fileName?: string
  diff?: string
  newFileContents?: string
  path?: string
  url?: string
  serverName?: string
  toolName?: string
  toolTitle?: string
  tool_name?: string
  tool_input?: Record<string, unknown>
  [key: string]: unknown
}

export type PermissionAction = 'approve_once' | 'approve_all' | 'deny'

export type StreamEvent =
  | { type: 'text'; content: string }
  | { type: 'reasoning'; content: string }
  | { type: 'status'; content: string }
  | {
      type: 'tool_call_start'
      toolCallId: string
      toolName: string
      title?: string
      input?: unknown
      status?: ToolStatus
    }
  | {
      type: 'tool_call_result'
      toolCallId: string
      output?: unknown
      error?: unknown
      status?: ToolStatus
    }
  | { type: 'tool_progress'; toolCallId: string; content: string }
  | { type: 'permission_request'; payload: PermissionRequestPayload }
  | { type: 'interrupted'; content?: string }
  | { type: 'done' }
  | { type: 'error'; content: string }
