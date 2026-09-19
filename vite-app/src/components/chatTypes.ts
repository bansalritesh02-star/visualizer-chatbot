export type ConnectionState = 'connecting' | 'connected' | 'disconnected'

export type UserMessage = {
  id: string
  type: 'user'
  text: string
}

export type MessageSegment =
  | { type: 'text'; content: string }
  | { type: 'reasoning'; content: string }
  | { type: 'error'; content: string }
  | {
      type: 'tool_call'
      toolCallId: string
      toolName: string
      input?: unknown
      output?: unknown
      status: 'pending' | 'done'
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
  | { type: 'tool_call_start'; toolCallId: string; toolName: string; input?: unknown }
  | { type: 'tool_call_result'; toolCallId: string; output?: unknown }
  | { type: 'permission_request'; payload: PermissionRequestPayload }
  | { type: 'done' }
  | { type: 'error'; content: string }
