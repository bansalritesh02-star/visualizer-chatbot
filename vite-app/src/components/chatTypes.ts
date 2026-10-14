export type ConnectionState = 'connecting' | 'connected' | 'disconnected'

export type UserMessage = {
  id: string
  type: 'user'
  text: string
}

export type TextMessageSegment = {
  type: 'text' | 'reasoning' | 'error' | 'status'
  content: string
}

export type ToolStatus = 'pending' | 'running' | 'completed' | 'error' | 'failed'

export type ToolCallSegment = {
  type: 'tool_call'
  toolCallId: string
  toolName: string
  title: string
  input: unknown
  output?: unknown
  error?: unknown
  progress?: string
  status: ToolStatus
}

export type MessageSegment = TextMessageSegment | ToolCallSegment

export type AssistantMessage = {
  id: string
  type: 'assistant'
  segments: MessageSegment[]
  isStreaming: boolean
}

export type Message = UserMessage | AssistantMessage

export type PermissionRequestPayload = {
  request_id: string
  kind: string
  intention?: string
  // shell
  fullCommandText?: string
  commands?: { identifier: string; readOnly: boolean }[]
  warning?: string
  // write
  fileName?: string
  diff?: string
  newFileContents?: string
  // read
  path?: string
  // url
  url?: string
  // mcp
  serverName?: string
  toolName?: string
  toolTitle?: string
  tool_name?: string
  tool_input?: Record<string, unknown>
  // Claude AskUserQuestion MCQ
  questions?: Array<{
    question: string
    header?: string
    options?: Array<{ label: string; description?: string }>
    multiSelect?: boolean
  }>
  [key: string]: unknown
}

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
