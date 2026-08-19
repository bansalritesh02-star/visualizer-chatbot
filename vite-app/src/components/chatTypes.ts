export type ConnectionState = 'connecting' | 'connected' | 'disconnected'

export type UserMessage = {
  id: string
  type: 'user'
  text: string
}

export type MessageSegment = {
  type: 'text' | 'reasoning' | 'tool_call' | 'error'
  content: string
}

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
  [key: string]: unknown
}

export type StreamEvent =
  | { type: 'text'; content: string }
  | { type: 'reasoning'; content: string }
  | { type: 'tool_call'; content: string }
  | { type: 'permission_request'; payload: PermissionRequestPayload }
  | { type: 'done' }
  | { type: 'error'; content: string }
