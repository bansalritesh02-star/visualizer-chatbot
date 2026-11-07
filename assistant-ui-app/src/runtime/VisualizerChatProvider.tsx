import {
  AssistantRuntimeProvider,
  useExternalStoreRuntime,
  type AppendMessage,
  type ThreadMessageLike,
} from '@assistant-ui/react'
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import {
  applyStreamEventToMessages,
  createGreetingMessage,
  generateSessionId,
} from './messageHelpers'
import { consumeSseResponse } from './sseProtocol'
import {
  agentDisplayName,
  defaultAgentForCodingAgent,
  DEFAULT_AGENT,
  type CodingAgent,
} from '@/components/AgentSelection'
import { useWorkspaceAgentPrefs } from '@/hooks/useWorkspaceAgentPrefs'
import type { AgentOption, PermissionAction, PermissionRequestPayload, StreamEvent } from './types'

type ChatStoreContextValue = {
  sessionId: string
  selectedAgent: AgentOption
  setSelectedAgent: (agent: AgentOption) => void
  codingAgent: CodingAgent | null
  isRunning: boolean
  permissionQueue: PermissionRequestPayload[]
  respondToPermission: (
    requestId: string,
    action: PermissionAction,
    feedback?: string,
    answers?: Record<string, string | string[]>,
  ) => Promise<void>
  clearChat: () => void
  sendText: (text: string) => Promise<void>
  cancel: () => void
}

const ChatStoreContext = createContext<ChatStoreContextValue | null>(null)

export function useVisualizerChatStore(): ChatStoreContextValue {
  const value = useContext(ChatStoreContext)
  if (!value) {
    throw new Error('useVisualizerChatStore must be used within VisualizerChatProvider')
  }
  return value
}

type VisualizerChatProviderProps = {
  children: ReactNode
}

export function VisualizerChatProvider({ children }: VisualizerChatProviderProps) {
  const [messages, setMessages] = useState<readonly ThreadMessageLike[]>([createGreetingMessage()])
  const [isRunning, setIsRunning] = useState(false)
  const [selectedAgent, setSelectedAgent] = useState<AgentOption>(DEFAULT_AGENT)
  const [permissionQueue, setPermissionQueue] = useState<PermissionRequestPayload[]>([])
  const sessionIdRef = useRef(generateSessionId())
  const selectedAgentRef = useRef(selectedAgent)
  const controllerRef = useRef<AbortController | null>(null)
  const pendingEventsRef = useRef<StreamEvent[]>([])
  const frameRef = useRef<number | null>(null)
  const { codingAgent } = useWorkspaceAgentPrefs()

  selectedAgentRef.current = selectedAgent

  useEffect(() => {
    if (codingAgent === undefined) {
      return
    }
    setSelectedAgent(defaultAgentForCodingAgent(codingAgent))
  }, [codingAgent])

  const clearPendingEvents = useCallback(() => {
    pendingEventsRef.current = []
    if (frameRef.current !== null) {
      cancelAnimationFrame(frameRef.current)
      frameRef.current = null
    }
  }, [])

  const flushEvents = useCallback(() => {
    frameRef.current = null
    const events = pendingEventsRef.current
    pendingEventsRef.current = []
    if (events.length === 0) return
    setMessages((previous) => events.reduce(applyStreamEventToMessages, previous))
  }, [])

  const handleStreamEvent = useCallback(
    (event: StreamEvent) => {
      if (event.type === 'permission_request') {
        setPermissionQueue((prev) => [...prev, event.payload])
        return
      }
      pendingEventsRef.current.push(event)
      if (frameRef.current === null) {
        frameRef.current = requestAnimationFrame(flushEvents)
      }
    },
    [flushEvents],
  )

  const cancel = useCallback(() => {
    clearPendingEvents()
    setPermissionQueue([])
    fetch(`/interrupt/${sessionIdRef.current}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ lm_type: selectedAgentRef.current }),
    }).catch(() => undefined)
    controllerRef.current?.abort()
    controllerRef.current = null
    setIsRunning(false)
    setMessages((previous) => applyStreamEventToMessages(previous, { type: 'interrupted' }))
  }, [clearPendingEvents])

  const consumePath = useCallback(
    async (path: string, body: Record<string, unknown>) => {
      if (controllerRef.current) {
        return
      }

      const controller = new AbortController()
      controllerRef.current = controller
      setIsRunning(true)

      try {
        const response = await fetch(path, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
          body: JSON.stringify(body),
          signal: controller.signal,
        })
        await consumeSseResponse(response, handleStreamEvent, controller.signal)
        handleStreamEvent({ type: 'done' })
      } catch (error) {
        if (!controller.signal.aborted) {
          const message = error instanceof Error ? error.message : 'The streaming request failed.'
          handleStreamEvent({ type: 'error', content: message })
        }
      } finally {
        if (controllerRef.current === controller) {
          controllerRef.current = null
          setIsRunning(false)
        }
      }
    },
    [handleStreamEvent],
  )

  const resume = useCallback(async () => {
    await consumePath(`/resume/${sessionIdRef.current}`, {
      lm_type: selectedAgentRef.current,
    })
  }, [consumePath])

  const respondToPermission = useCallback(
    async (
      requestId: string,
      action: PermissionAction,
      feedback?: string,
      answers?: Record<string, string | string[]>,
    ) => {
      setPermissionQueue((prev) => prev.filter((request) => request.request_id !== requestId))
      try {
        const response = await fetch(`/permission/${sessionIdRef.current}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ request_id: requestId, action, feedback, answers }),
        })
        if (!response.ok) {
          throw new Error(`Permission response failed (${response.status}).`)
        }
        await resume()
      } catch (error) {
        const message =
          error instanceof Error ? error.message : 'Failed to resume after the permission decision.'
        handleStreamEvent({ type: 'error', content: message })
      }
    },
    [handleStreamEvent, resume],
  )

  const sendText = useCallback(
    async (text: string) => {
      const trimmed = text.trim()
      if (!trimmed || controllerRef.current) {
        return
      }

      setMessages((previous) => [
        ...previous,
        { role: 'user', content: [{ type: 'text', text: trimmed }] },
        {
          role: 'assistant',
          content: [{ type: 'text', text: `Running ${agentDisplayName(selectedAgentRef.current)}…` }],
          status: { type: 'running' },
        },
      ])

      await consumePath('/api/chat', {
        messages: [{ role: 'user', content: trimmed }],
        threadId: sessionIdRef.current,
        session_id: sessionIdRef.current,
        lm_type: selectedAgentRef.current,
      })
    },
    [consumePath],
  )

  const onNew = useCallback(
    async (message: AppendMessage) => {
      const textPart = message.content.find((part) => part.type === 'text')
      if (!textPart || textPart.type !== 'text') {
        throw new Error('Only text content is supported')
      }
      await sendText(textPart.text)
    },
    [sendText],
  )

  const clearChat = useCallback(() => {
    clearPendingEvents()
    setPermissionQueue([])
    controllerRef.current?.abort()
    controllerRef.current = null
    setIsRunning(false)
    sessionIdRef.current = generateSessionId()
    setMessages([createGreetingMessage()])
  }, [clearPendingEvents])

  useEffect(() => () => clearPendingEvents(), [clearPendingEvents])

  const runtime = useExternalStoreRuntime<ThreadMessageLike>({
    messages,
    setMessages,
    isRunning,
    onNew,
    onCancel: async () => {
      cancel()
    },
    convertMessage: (message) => message,
  })

  const storeValue = useMemo<ChatStoreContextValue>(
    () => ({
      sessionId: sessionIdRef.current,
      selectedAgent,
      setSelectedAgent,
      codingAgent: codingAgent ?? null,
      isRunning,
      permissionQueue,
      respondToPermission,
      clearChat,
      sendText,
      cancel,
    }),
    [
      selectedAgent,
      codingAgent,
      isRunning,
      permissionQueue,
      respondToPermission,
      clearChat,
      sendText,
      cancel,
    ],
  )

  return (
    <ChatStoreContext.Provider value={storeValue}>
      <AssistantRuntimeProvider runtime={runtime}>{children}</AssistantRuntimeProvider>
    </ChatStoreContext.Provider>
  )
}
