import { useCallback, useEffect, useRef, useState } from 'react'
import type { PermissionRequestPayload, StreamEvent } from '../components/chatTypes'

type UseChatStreamArgs = {
  onEvent: (event: StreamEvent) => void
  modelType: string
  sessionId: string
  customAgent: string | null
}

type SsePayload = {
  token?: unknown
  type?: unknown
  content?: unknown
  done?: unknown
  error?: unknown
}

function parseSsePayload(rawPayload: string): StreamEvent | null {
  let payload: SsePayload
  try {
    payload = JSON.parse(rawPayload) as SsePayload
  } catch {
    return { type: 'error', content: 'The streaming server sent an invalid event.' }
  }

  if (payload.done === true) {
    return { type: 'done' }
  }
  if (typeof payload.error === 'string') {
    return { type: 'error', content: payload.error }
  }
  if (typeof payload.token === 'string') {
    return { type: 'text', content: payload.token }
  }
  if (
    (payload.type === 'text' || payload.type === 'reasoning' || payload.type === 'tool_call') &&
    typeof payload.content === 'string'
  ) {
    return { type: payload.type, content: payload.content }
  }
  if (
    payload.type === 'permission_request' &&
    payload.content &&
    typeof payload.content === 'object'
  ) {
    return { type: 'permission_request', payload: payload.content as PermissionRequestPayload }
  }

  return null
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

export function useChatStream({ onEvent, modelType, sessionId, customAgent }: UseChatStreamArgs) {
  const [isWaiting, setIsWaiting] = useState(false)
  const controllerRef = useRef<AbortController | null>(null)
  const sessionIdRef = useRef(sessionId)
  const onEventRef = useRef(onEvent)
  const modelTypeRef = useRef(modelType)
  const customAgentRef = useRef(customAgent)

  onEventRef.current = onEvent
  modelTypeRef.current = modelType
  customAgentRef.current = customAgent

  const cancel = useCallback(() => {
    // Tell the server to stop generating before dropping the HTTP connection.
    // Fire-and-forget: we don't await so the fetch abort can happen immediately.
    fetch(`/interrupt/${sessionIdRef.current}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ lm_type: modelTypeRef.current, custom_agent: customAgentRef.current }),
    }).catch(() => { /* best-effort — ignore network errors */ })

    controllerRef.current?.abort()
    controllerRef.current = null
    setIsWaiting(false)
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
          body: JSON.stringify({ message: text, lm_type: modelTypeRef.current, custom_agent: customAgentRef.current }),
          signal: controller.signal,
        })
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
    [],
  )

  useEffect(() => cancel, [cancel])

  return { isWaiting, sendMessage, cancel }
}