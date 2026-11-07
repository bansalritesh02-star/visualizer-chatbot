import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { ChatHeader } from './components/ChatHeader'
import { MessageComposer } from './components/MessageComposer.tsx'
import { MessageList } from './components/MessageList.tsx'
import { PermissionPrompt } from './components/PermissionPrompt.tsx'
import type { AssistantMessage, Message, MessageSegment, PermissionRequestPayload, StreamEvent, ToolCallSegment } from './components/chatTypes'
import {
  agentDisplayName,
  defaultAgentForCodingAgent,
  DEFAULT_AGENT,
  type AgentOption,
} from './components/AgentSelection'
import { useChatStream } from './hooks/useChatStream'
import { useChatSocket } from './hooks/useChatSocket'
import { useHealthCheck } from './hooks/useHealthCheck'
import { useWorkspaceAgentPrefs } from './hooks/useWorkspaceAgentPrefs'
import './App.css'

let nextMessageId = 0

type ThemeMode = 'light' | 'dark'

type VisualizerTheme = {
  mode: ThemeMode
  colors: Record<string, string>
}

type RgbColor = {
  red: number
  green: number
  blue: number
  alpha: number
}

const VISUALIZER_THEME_STORAGE_KEY = 'visualizerTheme'

function parseVisualizerTheme(serializedTheme: string | null): VisualizerTheme | undefined {
  if (!serializedTheme) {
    return undefined
  }

  try {
    const theme = JSON.parse(serializedTheme) as Partial<VisualizerTheme>
    if ((theme.mode === 'light' || theme.mode === 'dark') && theme.colors && typeof theme.colors === 'object') {
      return { mode: theme.mode, colors: theme.colors }
    }
  } catch {
    // Fall through to the default when the value can't be parsed.
  }

  return undefined
}

function readVisualizerTheme(): VisualizerTheme {
  // sessionStorage holds the most recently applied theme so a reload survives
  // even though the URL param only reflects the theme at initial page load.
  const storedTheme = parseVisualizerTheme(sessionStorage.getItem(VISUALIZER_THEME_STORAGE_KEY))
  if (storedTheme) {
    return storedTheme
  }

  const serializedTheme = new URLSearchParams(window.location.search).get('visualizerTheme')
  return parseVisualizerTheme(serializedTheme) ?? { mode: 'light', colors: {} }
}

function parseColor(value: string | undefined): RgbColor | undefined {
  const match = value?.match(/^rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)$/)
  if (!match) {
    return undefined
  }

  return {
    red: Number(match[1]),
    green: Number(match[2]),
    blue: Number(match[3]),
    alpha: match[4] === undefined ? 1 : Number(match[4]),
  }
}

function compositeColor(color: RgbColor, background: RgbColor): RgbColor {
  return {
    red: color.red * color.alpha + background.red * (1 - color.alpha),
    green: color.green * color.alpha + background.green * (1 - color.alpha),
    blue: color.blue * color.alpha + background.blue * (1 - color.alpha),
    alpha: 1,
  }
}

function relativeLuminance(color: RgbColor): number {
  const channel = (value: number) => {
    const normalized = value / 255
    return normalized <= 0.03928 ? normalized / 12.92 : ((normalized + 0.055) / 1.055) ** 2.4
  }

  return 0.2126 * channel(color.red) + 0.7152 * channel(color.green) + 0.0722 * channel(color.blue)
}

function contrastRatio(foreground: RgbColor, background: RgbColor): number {
  const foregroundLuminance = relativeLuminance(foreground)
  const backgroundLuminance = relativeLuminance(background)
  return (Math.max(foregroundLuminance, backgroundLuminance) + 0.05) /
    (Math.min(foregroundLuminance, backgroundLuminance) + 0.05)
}

function readableColor(foreground: string | undefined, background: string | undefined, fallback: string): string {
  const parsedForeground = parseColor(foreground)
  const parsedBackground = parseColor(background)
  if (!parsedForeground || !parsedBackground) {
    return foreground ?? fallback
  }

  const opaqueBackground = parsedBackground.alpha === 1
    ? parsedBackground
    : compositeColor(parsedBackground, { red: 0, green: 0, blue: 0, alpha: 1 })
  const opaqueForeground = parsedForeground.alpha === 1
    ? parsedForeground
    : compositeColor(parsedForeground, opaqueBackground)
  if (contrastRatio(opaqueForeground, opaqueBackground) >= 4.5) {
    return foreground ?? fallback
  }

  const white = { red: 255, green: 255, blue: 255, alpha: 1 }
  const black = { red: 0, green: 0, blue: 0, alpha: 1 }
  return contrastRatio(white, opaqueBackground) >= contrastRatio(black, opaqueBackground) ? '#fff' : '#000'
}

function createPaletteStyle(colors: Record<string, string>): CSSProperties {
  const color = (name: string) => colors[name]
  const textOnBase = readableColor(color('text'), color('base'), '#000')
  const textOnButton = readableColor(color('buttonText'), color('button'), '#fff')
  const textOnHighlight = readableColor(color('highlightedText'), color('highlight'), '#fff')
  const textOnDark = readableColor(color('brightText'), color('dark'), '#fff')
  const textOnAlternateBase = readableColor(color('text'), color('alternateBase'), '#000')
  return {
    '--accent': color('highlight'),
    '--accent-hover': color('link'),
    '--bg-app': color('window'),
    '--bg-code-block': color('dark'),
    '--bg-code-inline': color('alternateBase'),
    '--bg-header': color('button'),
    '--bg-input': color('base'),
    '--bg-message-bot': color('base'),
    '--bg-message-user': color('highlight'),
    '--bg-mic-btn': color('button'),
    '--bg-review-btn': color('button'),
    '--bg-review-btn-active': color('inactiveHighlight'),
    '--bg-tool-call': color('alternateBase'),
    '--border': color('mid'),
    '--border-review-active': color('highlight'),
    '--border-tool-call': color('highlight'),
    '--color-code-block': textOnDark,
    '--color-header-text': textOnButton,
    '--color-header-border': color('mid'),
    '--color-header-hover': color('alternateBase'),
    '--color-link': color('link'),
    '--color-inline-code': textOnAlternateBase,
    '--color-message-user': textOnHighlight,
    '--color-text': textOnBase,
    '--color-text-bot': textOnBase,
    '--color-text-muted': color('placeholderText'),
    '--color-text-reasoning': textOnBase,
    '--color-text-tool-call': textOnAlternateBase,
  } as CSSProperties
}

function generateSessionId(): string {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (ch) => {
    const random = Math.floor(Math.random() * 16)
    const value = ch === 'x' ? random : (random & 0x3) | 0x8
    return value.toString(16)
  })
}

function createUserMessage(text: string): Message {
  nextMessageId += 1
  return {
    id: String(nextMessageId),
    type: 'user',
    text,
  }
}

function createAssistantMessage(overrides: Partial<AssistantMessage> = {}): AssistantMessage {
  nextMessageId += 1
  return {
    id: String(nextMessageId),
    type: 'assistant',
    segments: [],
    isStreaming: false,
    ...overrides,
  }
}

function createTextSegment(content: string): MessageSegment {
  return { type: 'text', content }
}

function createStatusSegment(content: string): MessageSegment {
  return { type: 'status', content }
}

function appendSegment(message: AssistantMessage, segment: MessageSegment): AssistantMessage {
  const lastSegment = message.segments[message.segments.length - 1]
  if (lastSegment && segment.type !== 'tool_call' && lastSegment.type === segment.type) {
    return {
      ...message,
      segments: [...message.segments.slice(0, -1), { ...lastSegment, content: lastSegment.content + segment.content }],
    }
  }

  return { ...message, segments: [...message.segments, segment] }
}

function applyStreamEvent(messages: Message[], event: StreamEvent): Message[] {
  const messagesToUpdate = [...messages]
  const lastMessage = messagesToUpdate[messagesToUpdate.length - 1]
  const activeMessage =
    lastMessage?.type === 'assistant' && lastMessage.isStreaming
      ? lastMessage
      : createAssistantMessage({ isStreaming: true })

  if (event.type === 'done') {
    if (lastMessage?.type === 'assistant' && lastMessage.isStreaming) {
      messagesToUpdate[messagesToUpdate.length - 1] = {
        ...lastMessage,
        isStreaming: false,
        segments: lastMessage.segments
          .filter((segment) => segment.type !== 'status')
          .map((segment) =>
            segment.type === 'tool_call' &&
            (segment.status === 'running' || segment.status === 'pending')
              ? { ...segment, status: 'completed' as const }
              : segment,
          ),
      }
    }
    return messagesToUpdate
  }

  if (event.type === 'interrupted') {
    if (lastMessage?.type === 'assistant' && lastMessage.isStreaming) {
      messagesToUpdate[messagesToUpdate.length - 1] = {
        ...lastMessage,
        isStreaming: false,
        segments: lastMessage.segments.map((segment) => {
          if (segment.type === 'status') {
            return { type: 'text' as const, content: event.content || 'Generation stopped.' }
          }
          if (
            segment.type === 'tool_call' &&
            (segment.status === 'running' || segment.status === 'pending')
          ) {
            return { ...segment, status: 'failed' as const, progress: 'Stopped by user' }
          }
          return segment
        }),
      }
    }
    return messagesToUpdate
  }

  if (event.type === 'error') {
    const failedMessage = {
      ...appendSegment(activeMessage, { type: 'error', content: event.content }),
      isStreaming: false,
    }
    if (activeMessage === lastMessage) {
      messagesToUpdate[messagesToUpdate.length - 1] = failedMessage
    } else {
      messagesToUpdate.push(failedMessage)
    }
    return messagesToUpdate
  }

  if (event.type === 'permission_request') {
    // Permission prompts are handled out-of-band via permissionQueue state in
    // App(); they never become a message segment.
    return messagesToUpdate
  }

  if (event.type === 'tool_call_start') {
    const existingIndex = activeMessage.segments.findIndex(
      (segment) => segment.type === 'tool_call' && segment.toolCallId === event.toolCallId,
    )
    const existing = existingIndex >= 0
      ? activeMessage.segments[existingIndex] as ToolCallSegment
      : undefined
    const toolSegment: ToolCallSegment = {
      type: 'tool_call',
      toolCallId: event.toolCallId,
      toolName: event.toolName,
      title: event.title || existing?.title || event.toolName,
      input: event.input ?? existing?.input ?? {},
      status: event.status || existing?.status || 'running',
      output: existing?.output,
      error: existing?.error,
      progress: existing?.progress,
    }
    const updatedMessage = existing
      ? {
          ...activeMessage,
          segments: activeMessage.segments.map((segment, index) =>
            index === existingIndex ? toolSegment : segment,
          ),
        }
      : appendSegment(activeMessage, toolSegment)
    if (activeMessage === lastMessage) {
      messagesToUpdate[messagesToUpdate.length - 1] = updatedMessage
    } else {
      messagesToUpdate.push(updatedMessage)
    }
    return messagesToUpdate
  }

  if (event.type === 'tool_call_result' || event.type === 'tool_progress') {
    let matched = false
    for (let i = messagesToUpdate.length - 1; i >= 0; i -= 1) {
      const candidate = messagesToUpdate[i]
      if (candidate.type !== 'assistant') continue
      const existingIndex = candidate.segments.findIndex(
        (segment) => segment.type === 'tool_call' && segment.toolCallId === event.toolCallId,
      )
      if (existingIndex >= 0) {
        const existing = candidate.segments[existingIndex] as ToolCallSegment
        const updated = event.type === 'tool_progress'
          ? { ...existing, progress: event.content }
          : {
              ...existing,
              status: event.status || (event.error ? 'error' as const : 'completed' as const),
              output: event.output == null || event.output === '' ? existing.output : event.output,
              error: event.error ?? existing.error,
            }
        messagesToUpdate[i] = {
          ...candidate,
          segments: candidate.segments.map((segment, index) =>
            index === existingIndex ? updated : segment,
          ),
        }
        matched = true
        break
      }
    }
    if (!matched) {
      const placeholder: ToolCallSegment = {
        type: 'tool_call',
        toolCallId: event.toolCallId,
        toolName: 'tool',
        title: 'Tool',
        input: {},
        status: event.type === 'tool_progress'
          ? 'running'
          : event.status || (event.error ? 'error' : 'completed'),
        progress: event.type === 'tool_progress' ? event.content : undefined,
        output: event.type === 'tool_call_result' ? event.output : undefined,
        error: event.type === 'tool_call_result' ? event.error : undefined,
      }
      const updatedMessage = appendSegment(activeMessage, placeholder)
      if (activeMessage === lastMessage) {
        messagesToUpdate[messagesToUpdate.length - 1] = updatedMessage
      } else {
        messagesToUpdate.push(updatedMessage)
      }
    }
    return messagesToUpdate
  }

  const updatedMessage = appendSegment(activeMessage, event)
  if (activeMessage === lastMessage) {
    messagesToUpdate[messagesToUpdate.length - 1] = updatedMessage
  } else {
    messagesToUpdate.push(updatedMessage)
  }
  return messagesToUpdate
}

// Qt WebEngine intercepts Ctrl+C before the browser clipboard API fires.
// This handler runs first in the capture phase and uses execCommand('copy')
// which Qt WebEngine honours for selected text.
function useQtCopyFix() {
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'c' && (e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey) {
        const selection = window.getSelection()
        if (selection && selection.toString().length > 0) {
          // execCommand is synchronous and works in Qt WebEngine contexts where
          // the async Clipboard API is blocked or unavailable.
          document.execCommand('copy')
          e.stopPropagation()
        }
      }
    }
    document.addEventListener('keydown', handleKeyDown, true)
    return () => document.removeEventListener('keydown', handleKeyDown, true)
  }, [])
}

function App() {
  useQtCopyFix()
  const initialVisualizerTheme = readVisualizerTheme()
  const [messages, setMessages] = useState<Message[]>([
    createAssistantMessage({ segments: [createTextSegment('Hello! I am the Visualizer assistant. How can I help you today?')] }),
  ])
  const [selectedAgent, setSelectedAgent] = useState<AgentOption>(DEFAULT_AGENT)
  const [streamMode] = useState(true)
  const [theme, setTheme] = useState<ThemeMode>(initialVisualizerTheme.mode)
  const [themeColors, setThemeColors] = useState<Record<string, string>>(initialVisualizerTheme.colors)
  // Single session ID shared by both SSE and WebSocket hooks so the server
  // sees the same session regardless of which transport is active.
  const sessionIdRef = useRef(generateSessionId())
  const pendingStreamEventsRef = useRef<StreamEvent[]>([])
  const streamFrameRef = useRef<number | null>(null)
  const [permissionQueue, setPermissionQueue] = useState<PermissionRequestPayload[]>([])
  const { codingAgent } = useWorkspaceAgentPrefs()

  useEffect(() => {
    if (codingAgent === undefined) {
      return
    }
    setSelectedAgent(defaultAgentForCodingAgent(codingAgent))
  }, [codingAgent])

  useEffect(() => {
    const handleVisualizerThemeChange = (event: Event) => {
      const themeChange = event as CustomEvent<VisualizerTheme>
      if ((themeChange.detail?.mode === 'dark' || themeChange.detail?.mode === 'light') && themeChange.detail.colors) {
        setTheme(themeChange.detail.mode)
        setThemeColors(themeChange.detail.colors)
        sessionStorage.setItem(VISUALIZER_THEME_STORAGE_KEY, JSON.stringify(themeChange.detail))
      }
    }

    window.addEventListener('visualizer-theme-change', handleVisualizerThemeChange)
    return () => window.removeEventListener('visualizer-theme-change', handleVisualizerThemeChange)
  }, [])

  const { connectionState, isWaiting: socketWaiting, progressText, connect, disconnect, sendMessage: sendSocketMessage } = useChatSocket({
    onBotMessage: (text) => {
      setMessages((prev) => [...prev, createAssistantMessage({ segments: [createTextSegment(text)] })])
    },
    modelType: selectedAgent,
    sessionId: sessionIdRef.current,
  })

  const clearPendingStreamEvents = () => {
    pendingStreamEventsRef.current = []
    if (streamFrameRef.current !== null) {
      cancelAnimationFrame(streamFrameRef.current)
      streamFrameRef.current = null
    }
  }

  const flushStreamEvents = () => {
    streamFrameRef.current = null
    const events = pendingStreamEventsRef.current
    pendingStreamEventsRef.current = []
    if (events.length > 0) {
      setMessages((previousMessages) => events.reduce(applyStreamEvent, previousMessages))
    }
  }

  const handleStreamEvent = (event: StreamEvent) => {
    if (event.type === 'permission_request') {
      setPermissionQueue((prev) => [...prev, event.payload])
      return
    }
    pendingStreamEventsRef.current.push(event)
    if (streamFrameRef.current === null) {
      streamFrameRef.current = requestAnimationFrame(flushStreamEvents)
    }
  }

  // Sends the user's decision to the backend so the blocked tool call can
  // proceed (approve_once / approve_all / deny), then reopens the SSE stream
  // that the server suspended while it awaited the decision (see backend.py's
  // /permission + /resume endpoints).
  const respondToPermission = async (
    requestId: string,
    action: 'approve_once' | 'approve_all' | 'deny',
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
      await resumeStream()
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to resume after the permission decision.'
      handleStreamEvent({ type: 'error', content: message })
    }
  }

  const { isWaiting: streamWaiting, sendMessage: sendStreamMessage, resume: resumeStream, cancel: cancelStream } = useChatStream({
    onEvent: handleStreamEvent,
    modelType: selectedAgent,
    sessionId: sessionIdRef.current,
  })

  useEffect(() => clearPendingStreamEvents, [])

  // Exposed to MessageComposer so the user can abort a hung or slow request.
  const handleStop = () => {
    clearPendingStreamEvents()
    setMessages((previousMessages) =>
      applyStreamEvent(previousMessages, { type: 'interrupted' }),
    )
    setPermissionQueue([])
    cancelStream()
  }

  useEffect(() => {
    if (streamMode) {
      disconnect()
    } else {
      connect()
    }
  }, [connect, disconnect, streamMode])

  const handleClearChat = () => {
    handleStop()
    setPermissionQueue([])
    setMessages([createAssistantMessage({ segments: [createTextSegment('Hello! I am the Visualizer assistant. How can I help you today?')] })])
  }

  const handleSend = async (text: string) => {
    setMessages((prev) => [
      ...prev,
      createUserMessage(text),
      createAssistantMessage({
        isStreaming: true,
        segments: [createStatusSegment(`Running ${agentDisplayName(selectedAgent)}…`)],
      }),
    ])
    if (streamMode) {
      await sendStreamMessage(text)
      return
    }
    if (!sendSocketMessage(text)) {
      setMessages((prev) => [...prev, createAssistantMessage({ segments: [createTextSegment('(Not connected to server.)')] })])
    }
  }

  // Kept in a ref so the Write_Query listener (registered once) always calls the latest handleSend.
  const handleSendRef = useRef(handleSend)
  handleSendRef.current = handleSend

  useEffect(() => {
    const handleWriteQuery = (event: Event) => {
      const query = (event as CustomEvent<string>).detail

      if (typeof query !== 'string' || !query.trim()) {
        return
      }

      console.log('Copilot query:', query)
      void handleSendRef.current(query)
    }

    window.addEventListener('Write_Query', handleWriteQuery)
    return () => window.removeEventListener('Write_Query', handleWriteQuery)
  }, [])

  useEffect(() => {
    const handleVisualizerSendMessage = (event: Event) => {
      const text = (event as CustomEvent<{ text?: string }>).detail?.text?.trim()
      if (!text) {
        return
      }

      void handleSendRef.current(text)
    }

    window.addEventListener('visualizer-send-message', handleVisualizerSendMessage)
    return () => window.removeEventListener('visualizer-send-message', handleVisualizerSendMessage)
  }, [])

  const healthStatus = useHealthCheck()

  const isWaiting = streamMode ? streamWaiting : socketWaiting

  return (
    <div className="chat-container" data-theme={theme} style={createPaletteStyle(themeColors)}>
      <ChatHeader
        connectionState={connectionState}
        onClearChat={handleClearChat}
        onRefresh={() => window.location.reload()}
        selectedAgent={selectedAgent}
        onSelectAgent={setSelectedAgent}
        isWaiting={isWaiting}
        healthStatus={healthStatus}
        codingAgent={codingAgent ?? null}
      />
      <MessageList messages={messages} isWaiting={isWaiting} progressText={progressText} agentLabel={agentDisplayName(selectedAgent)} />
      {permissionQueue[0] && (
        <PermissionPrompt
          request={permissionQueue[0]}
          queuedCount={permissionQueue.length - 1}
          onRespond={respondToPermission}
        />
      )}
      <MessageComposer onSend={handleSend} disabled={isWaiting} onStop={streamMode ? handleStop : undefined} isStopping={streamWaiting} />
    </div>
  )
}

export default App
