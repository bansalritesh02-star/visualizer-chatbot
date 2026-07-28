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

export type StreamEvent =
  | { type: 'text'; content: string }
  | { type: 'reasoning'; content: string }
  | { type: 'tool_call'; content: string }
  | { type: 'done' }
  | { type: 'error'; content: string }
