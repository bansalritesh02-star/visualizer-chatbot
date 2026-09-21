import type { ThreadMessageLike } from '@assistant-ui/react'
import type { StreamEvent } from './types'

type ContentPart = Exclude<ThreadMessageLike['content'], string>[number]

type ToolCallPart = Extract<ContentPart, { type: 'tool-call' }>

function isToolCallPart(part: ContentPart): part is ToolCallPart {
  return part.type === 'tool-call'
}

function stringifyJson(value: unknown): string {
  if (typeof value === 'string') return value
  try {
    return JSON.stringify(value, null, 2) ?? String(value)
  } catch {
    return String(value)
  }
}

function ensureAssistantMessage(messages: readonly ThreadMessageLike[]): ThreadMessageLike[] {
  const last = messages[messages.length - 1]
  if (last?.role === 'assistant') {
    return [...messages]
  }
  return [
    ...messages,
    {
      role: 'assistant',
      content: [],
      status: { type: 'running' },
    },
  ]
}

function updateAssistantContent(
  messages: readonly ThreadMessageLike[],
  updater: (content: ContentPart[]) => ContentPart[],
  status?: ThreadMessageLike['status'],
): ThreadMessageLike[] {
  const next = ensureAssistantMessage(messages)
  const last = next[next.length - 1]!
  const content = Array.isArray(last.content)
    ? ([...last.content] as ContentPart[])
    : [{ type: 'text' as const, text: String(last.content) }]

  next[next.length - 1] = {
    ...last,
    content: updater(content),
    ...(status ? { status } : {}),
  }
  return next
}

function appendOrMergeText(
  content: ContentPart[],
  type: 'text' | 'reasoning',
  delta: string,
): ContentPart[] {
  const last = content[content.length - 1]
  if (last && last.type === type && 'text' in last) {
    const updated = [...content]
    updated[updated.length - 1] = {
      ...last,
      text: `${(last as { text: string }).text}${delta}`,
    } as ContentPart
    return updated
  }
  if (type === 'reasoning') {
    return [...content, { type: 'reasoning', text: delta } as ContentPart]
  }
  return [...content, { type: 'text', text: delta }]
}

function upsertToolCall(
  content: ContentPart[],
  event: Extract<StreamEvent, { type: 'tool_call_start' }>,
): ContentPart[] {
  const existingIndex = content.findIndex(
    (part) => isToolCallPart(part) && part.toolCallId === event.toolCallId,
  )
  const argsText = stringifyJson(event.input ?? {})
  const nextPart = {
    type: 'tool-call' as const,
    toolCallId: event.toolCallId,
    toolName: event.toolName,
    args: (event.input ?? {}) as ToolCallPart['args'],
    argsText,
    artifact: {
      title: event.title,
      progressStatus: event.status ?? 'running',
    },
  } as ToolCallPart

  if (existingIndex >= 0) {
    const existing = content[existingIndex] as ToolCallPart
    const updated = [...content]
    updated[existingIndex] = {
      ...existing,
      ...nextPart,
      result: existing.result,
      args: event.input != null ? nextPart.args : existing.args,
      argsText: event.input != null ? argsText : existing.argsText,
      artifact: {
        ...(typeof existing.artifact === 'object' && existing.artifact ? existing.artifact : {}),
        ...(typeof nextPart.artifact === 'object' && nextPart.artifact ? nextPart.artifact : {}),
      },
    }
    return updated
  }

  return [...content, nextPart]
}

function updateToolCallResult(
  content: ContentPart[],
  event: Extract<StreamEvent, { type: 'tool_call_result' | 'tool_progress' }>,
): ContentPart[] {
  const existingIndex = content.findIndex(
    (part) => isToolCallPart(part) && part.toolCallId === event.toolCallId,
  )

  if (existingIndex < 0) {
    return [
      ...content,
      {
        type: 'tool-call' as const,
        toolCallId: event.toolCallId,
        toolName: 'tool',
        args: {},
        argsText: '{}',
        ...(event.type === 'tool_call_result' && event.output !== undefined
          ? { result: event.output }
          : {}),
        isError: event.type === 'tool_call_result' && event.error != null,
        artifact:
          event.type === 'tool_progress'
            ? { progress: event.content, progressStatus: 'running' }
            : {
                progressStatus: event.error != null ? 'error' : event.status || 'completed',
                error: event.type === 'tool_call_result' ? event.error : undefined,
              },
      },
    ]
  }

  const existing = content[existingIndex] as ToolCallPart
  const updated = [...content]
  if (event.type === 'tool_progress') {
    updated[existingIndex] = {
      ...existing,
      artifact: {
        ...(typeof existing.artifact === 'object' && existing.artifact ? existing.artifact : {}),
        progress: event.content,
        progressStatus: 'running',
      },
    }
  } else {
    updated[existingIndex] = {
      ...existing,
      result: event.output === undefined || event.output === '' ? existing.result : event.output,
      isError: event.error != null || event.status === 'error' || event.status === 'failed',
      artifact: {
        ...(typeof existing.artifact === 'object' && existing.artifact ? existing.artifact : {}),
        progressStatus: event.error != null ? 'error' : event.status || 'completed',
        error: event.error,
      },
    }
  }
  return updated
}

export function applyStreamEventToMessages(
  messages: readonly ThreadMessageLike[],
  event: StreamEvent,
): ThreadMessageLike[] {
  if (event.type === 'permission_request') {
    return [...messages]
  }

  if (event.type === 'done') {
    return updateAssistantContent(
      messages,
      (content) =>
        content.map((part) => {
          if (!isToolCallPart(part)) return part
          const artifact =
            typeof part.artifact === 'object' && part.artifact ? { ...part.artifact } : {}
          if ((artifact as { progressStatus?: string }).progressStatus === 'running') {
            return {
              ...part,
              artifact: { ...artifact, progressStatus: 'completed' },
            }
          }
          return part
        }),
      { type: 'complete', reason: 'stop' },
    )
  }

  if (event.type === 'interrupted') {
    return updateAssistantContent(
      messages,
      (content) => {
        const next = content.map((part) => {
          if (!isToolCallPart(part)) return part
          const artifact =
            typeof part.artifact === 'object' && part.artifact ? { ...part.artifact } : {}
          if ((artifact as { progressStatus?: string }).progressStatus === 'running') {
            return {
              ...part,
              artifact: { ...artifact, progressStatus: 'failed', progress: 'Stopped by user' },
            }
          }
          return part
        })
        if (next.length === 0) {
          return [{ type: 'text', text: event.content || 'Generation stopped.' }]
        }
        return next
      },
      { type: 'incomplete', reason: 'cancelled' },
    )
  }

  if (event.type === 'error') {
    return updateAssistantContent(
      messages,
      (content) => [...content, { type: 'text', text: event.content }],
      { type: 'incomplete', reason: 'error', error: event.content },
    )
  }

  if (event.type === 'text') {
    return updateAssistantContent(messages, (content) => appendOrMergeText(content, 'text', event.content), {
      type: 'running',
    })
  }

  if (event.type === 'reasoning') {
    return updateAssistantContent(
      messages,
      (content) => appendOrMergeText(content, 'reasoning', event.content),
      { type: 'running' },
    )
  }

  if (event.type === 'status') {
    return updateAssistantContent(
      messages,
      (content) => appendOrMergeText(content, 'text', event.content ? `${event.content}\n` : ''),
      { type: 'running' },
    )
  }

  if (event.type === 'tool_call_start') {
    return updateAssistantContent(messages, (content) => upsertToolCall(content, event), {
      type: 'running',
    })
  }

  if (event.type === 'tool_call_result' || event.type === 'tool_progress') {
    return updateAssistantContent(messages, (content) => updateToolCallResult(content, event), {
      type: 'running',
    })
  }

  return [...messages]
}

export function createGreetingMessage(): ThreadMessageLike {
  return {
    role: 'assistant',
    content: [
      {
        type: 'text',
        text: 'Hello! I am the Visualizer assistant. How can I help you today?',
      },
    ],
    status: { type: 'complete', reason: 'stop' },
  }
}

export function generateSessionId(): string {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (ch) => {
    const random = Math.floor(Math.random() * 16)
    const value = ch === 'x' ? random : (random & 0x3) | 0x8
    return value.toString(16)
  })
}
