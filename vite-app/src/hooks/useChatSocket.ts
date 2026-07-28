import { useCallback, useEffect, useRef, useState } from 'react'
import type { ConnectionState } from '../components/chatTypes'

type UseChatSocketArgs = {
  onBotMessage: (text: string) => void
  onProgressMessage?: (text: string) => void
  modelType: string
  sessionId: string
  onWaitingChange?: (waiting: boolean) => void
}

// Normalizes raw WebSocket text that may arrive as a JSON envelope
// `{"type":"text","content":"..."}` from some server paths, stripping any
// trailing <tool_call> marker that leaks through.
function normalizeSocketText(raw: string): string {
  const trimmed = raw.trim()
  if (!trimmed.startsWith('{') || !trimmed.endsWith('}')) return raw
  try {
    const parsed = JSON.parse(trimmed) as { type?: unknown; content?: unknown }
    if (parsed.type === 'text' && typeof parsed.content === 'string') {
      return parsed.content.replace(/\n?<tool_call>\s*$/, '')
    }
  } catch { /* not JSON — use raw */ }
  return raw
}

export function useChatSocket({ onBotMessage, onProgressMessage, modelType, sessionId, onWaitingChange }: UseChatSocketArgs) {
  const [connectionState, setConnectionState] = useState<ConnectionState>('disconnected')
  const [isWaiting, setIsWaiting] = useState(false)
  const [progressText, setProgressText] = useState<string>('')
  const wsRef = useRef<WebSocket | null>(null)
  const sessionIdRef = useRef<string>(sessionId)
  const onBotMessageRef = useRef(onBotMessage)
  const onProgressMessageRef = useRef(onProgressMessage)
  const modelTypeRef = useRef(modelType)
  const onWaitingChangeRef = useRef(onWaitingChange)

  onBotMessageRef.current = onBotMessage
  onProgressMessageRef.current = onProgressMessage
  modelTypeRef.current = modelType
  onWaitingChangeRef.current = onWaitingChange

  const setWaiting = useCallback((val: boolean) => {
    setIsWaiting(val)
    if (!val) setProgressText('')
    onWaitingChangeRef.current?.(val)
  }, [])

  const connect = useCallback(() => {
    const existingSocket = wsRef.current
    if (
      existingSocket &&
      (existingSocket.readyState === WebSocket.OPEN ||
        existingSocket.readyState === WebSocket.CONNECTING)
    ) {
      return
    }

    setConnectionState('connecting')
    const encodedModelType = encodeURIComponent(modelTypeRef.current)
    const wsProtocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
    const socket = new WebSocket(`${wsProtocol}://${window.location.host}/chat/${sessionIdRef.current}?lm_type=${encodedModelType}`)
    wsRef.current = socket

    const timeoutId = window.setTimeout(() => {
      if (socket.readyState !== WebSocket.OPEN) {
        socket.close()
        wsRef.current = null
        setConnectionState('disconnected')
      }
    }, 3000)

    socket.onopen = () => {
      window.clearTimeout(timeoutId)
      setConnectionState('connected')
    }

    socket.onmessage = (event) => {
      const raw = String(event.data)
      try {
        const parsed = JSON.parse(raw) as { type?: string; content?: string }
        if (parsed.type === 'progress' && typeof parsed.content === 'string') {
          setProgressText(parsed.content)
          onProgressMessageRef.current?.(parsed.content)
          return
        }
      } catch { /* not JSON — fall through */ }
      setWaiting(false)
      // Normalize at the boundary so consumers always receive plain text.
      onBotMessageRef.current(normalizeSocketText(raw))
    }

    socket.onerror = () => {
      window.clearTimeout(timeoutId)
      wsRef.current = null
      setWaiting(false)
      setConnectionState('disconnected')
    }

    socket.onclose = () => {
      window.clearTimeout(timeoutId)
      wsRef.current = null
      setWaiting(false)
      setConnectionState('disconnected')
    }
  }, [])

  const sendMessage = useCallback((text: string): boolean => {
    const socket = wsRef.current
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      return false
    }

    setWaiting(true)
    socket.send(text)
    return true
  }, [setWaiting])

  const disconnect = useCallback(() => {
    const socket = wsRef.current
    if (!socket) {
      setConnectionState('disconnected')
      return
    }

    wsRef.current = null
    setWaiting(false)
    setConnectionState('disconnected')
    socket.close()
  }, [setWaiting])

  useEffect(() => {
    return () => {
      if (wsRef.current) {
        wsRef.current.close()
        wsRef.current = null
      }
    }
  }, [])

  return {
    connectionState,
    isWaiting,
    progressText,
    connect,
    disconnect,
    sendMessage,
  }
}
