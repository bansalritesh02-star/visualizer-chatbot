import type { PermissionRequestPayload, StreamEvent, ToolStatus } from './types'

type SsePayload = {
  type?: unknown
  delta?: unknown
  errorText?: unknown
  toolCallId?: unknown
  toolName?: unknown
  title?: unknown
  input?: unknown
  output?: unknown
  error?: unknown
  status?: unknown
  content?: unknown
  data?: unknown
}

function parseToolStatus(value: unknown): ToolStatus | undefined {
  if (value === 'in_progress' || value === 'started') return 'running'
  if (value === 'success' || value === 'done') return 'completed'
  return value === 'pending' ||
    value === 'running' ||
    value === 'completed' ||
    value === 'error' ||
    value === 'failed'
    ? value
    : undefined
}

export function parseSsePayload(rawPayload: string): StreamEvent | null {
  if (rawPayload === '[DONE]') {
    return null
  }

  let payload: SsePayload
  try {
    payload = JSON.parse(rawPayload) as SsePayload
  } catch {
    return { type: 'error', content: 'The streaming server sent an invalid event.' }
  }

  switch (payload.type) {
    case 'text-delta':
      return typeof payload.delta === 'string' ? { type: 'text', content: payload.delta } : null
    case 'reasoning-delta':
      return typeof payload.delta === 'string' ? { type: 'reasoning', content: payload.delta } : null
    case 'tool-input-available':
      return typeof payload.toolCallId === 'string'
        ? {
            type: 'tool_call_start',
            toolCallId: payload.toolCallId,
            toolName: typeof payload.toolName === 'string' ? payload.toolName : 'unknown',
            title: typeof payload.title === 'string' ? payload.title : undefined,
            input: payload.input,
            status: parseToolStatus(payload.status),
          }
        : null
    case 'tool-output-available':
      return typeof payload.toolCallId === 'string'
        ? {
            type: 'tool_call_result',
            toolCallId: payload.toolCallId,
            output: payload.output,
            error: payload.error,
            status: parseToolStatus(payload.status),
          }
        : null
    case 'error':
      return {
        type: 'error',
        content: typeof payload.errorText === 'string' ? payload.errorText : 'Unknown error',
      }
    case 'finish':
      return { type: 'done' }
    case 'data-permission_request':
      return payload.data && typeof payload.data === 'object'
        ? { type: 'permission_request', payload: payload.data as PermissionRequestPayload }
        : null
    case 'data-tool_progress': {
      const data = payload.data as { toolCallId?: unknown; content?: unknown } | undefined
      return data && typeof data.toolCallId === 'string' && typeof data.content === 'string'
        ? { type: 'tool_progress', toolCallId: data.toolCallId, content: data.content }
        : null
    }
    case 'data-interrupted': {
      const data = payload.data as { content?: unknown } | undefined
      return {
        type: 'interrupted',
        content: data && typeof data.content === 'string' ? data.content : undefined,
      }
    }
    default:
      return null
  }
}

function splitSseEvents(chunk: string): { events: string[]; remainder: string } {
  const frames = chunk.split(/\r?\n\r?\n/)
  const remainder = frames.pop() ?? ''
  const events = frames
    .map((frame) =>
      frame
        .split(/\r?\n/)
        .filter((line) => line.startsWith('data:'))
        .map((line) => line.slice(5).trimStart())
        .join('\n'),
    )
    .filter(Boolean)

  return { events, remainder }
}

export async function consumeSseResponse(
  response: Response,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  if (!response.ok || !response.body) {
    throw new Error(`Streaming request failed (${response.status}).`)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let pending = ''

  while (true) {
    if (signal?.aborted) {
      await reader.cancel().catch(() => undefined)
      break
    }

    const { done, value } = await reader.read()
    if (value) {
      pending += decoder.decode(value, { stream: true })
    }
    if (done) {
      pending += decoder.decode()
    }

    const { events, remainder } = splitSseEvents(pending)
    pending = remainder

    for (const rawEvent of events) {
      const event = parseSsePayload(rawEvent)
      if (event) {
        onEvent(event)
      }
    }

    if (done) {
      break
    }
  }
}
