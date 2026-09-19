import { useCallback, useEffect, useRef, useState } from 'react'
import type { PermissionRequestPayload, StreamEvent, ToolStatus } from '../components/chatTypes'

type UseChatStreamArgs = {
  onEvent: (event: StreamEvent) => void
  modelType: string
  sessionId: string
}

// Shape produced by backend.py's _data_stream_protocol() (Vercel AI SDK Data
// Stream Protocol), plus the passthrough "permission_request" event.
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

function parseSsePayload(rawPayload: string): StreamEvent | null {
  // Terminal marker required by the SSE contract, not a JSON event.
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
      return { type: 'error', content: typeof payload.errorText === 'string' ? payload.errorText : 'Unknown error' }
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
    // "start" / "text-start" / "text-end" / "reasoning-start" / "reasoning-end"
    // are lifecycle markers only — nothing to render.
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

export function useChatStream({ onEvent, modelType, sessionId }: UseChatStreamArgs) {
  const [isWaiting, setIsWaiting] = useState(false)
  const controllerRef = useRef<AbortController | null>(null)
  const sessionIdRef = useRef(sessionId)
  const onEventRef = useRef(onEvent)
  const modelTypeRef = useRef(modelType)

  onEventRef.current = onEvent
  modelTypeRef.current = modelType

  const cancel = useCallback(() => {
    // Tell the server to stop generating before dropping the HTTP connection.
    // Fire-and-forget: we don't await so the fetch abort can happen immediately.
    fetch(`/interrupt/${sessionIdRef.current}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ lm_type: modelTypeRef.current }),
    }).catch(() => { /* best-effort — ignore network errors */ })

    controllerRef.current?.abort()
    controllerRef.current = null
    setIsWaiting(false)
  }, [])

  // Reads SSE frames off *response* and dispatches parsed events until the
  // stream ends. Shared by sendMessage (/chat) and resume (/resume) since
  // both speak the same data-stream-protocol wire format.
  const consumeStream = useCallback(async (response: Response): Promise<boolean> => {
    if (!response.ok || !response.body) {
      throw new Error(`Streaming request failed (${response.status}).`)
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let pending = ''

    while (true) {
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
          onEventRef.current(event)
        }
      }

      if (done) {
        break
      }
    }
    return true
  }, [])

  const sendMessage = useCallback(
    async (text: string): Promise<boolean> => {
      if (controllerRef.current) {
        return false
      }

      const controller = new AbortController()
      controllerRef.current = controller
      setIsWaiting(true)

      try {
        const response = await fetch(`/chat/${sessionIdRef.current}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
          body: JSON.stringify({ message: text, lm_type: modelTypeRef.current }),
          signal: controller.signal,
        })
        return await consumeStream(response)
      } catch (error) {
        if (!controller.signal.aborted) {
          const message = error instanceof Error ? error.message : 'The streaming request failed.'
          onEventRef.current({ type: 'error', content: message })
        }
        return false
      } finally {
        if (controllerRef.current === controller) {
          controllerRef.current = null
          setIsWaiting(false)
        }
      }
    },
    [consumeStream],
  )

  // Opens a fresh SSE connection to pick up the events the server withheld
  // while a permission decision was pending (see backend.py's /resume).
  const resume = useCallback(
    async (): Promise<boolean> => {
      if (controllerRef.current) {
        return false
      }

      const controller = new AbortController()
      controllerRef.current = controller
      setIsWaiting(true)

      try {
        const response = await fetch(`/resume/${sessionIdRef.current}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
          body: JSON.stringify({ lm_type: modelTypeRef.current }),
          signal: controller.signal,
        })
        return await consumeStream(response)
      } catch (error) {
        if (!controller.signal.aborted) {
          const message = error instanceof Error ? error.message : 'The resume request failed.'
          onEventRef.current({ type: 'error', content: message })
        }
        return false
      } finally {
        if (controllerRef.current === controller) {
          controllerRef.current = null
          setIsWaiting(false)
        }
      }
    },
    [consumeStream],
  )

  useEffect(() => cancel, [cancel])

  return { isWaiting, sendMessage, resume, cancel }
}