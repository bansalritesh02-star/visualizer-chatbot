import { useEffect, useRef, useState } from 'react'
import { ChatHeader } from './components/ChatHeader'
import { MessageComposer } from './components/MessageComposer.tsx'
import { MessageList } from './components/MessageList.tsx'
import type { AssistantMessage, Message, MessageSegment, StreamEvent } from './components/chatTypes'
import type { AgentOption } from './components/AgentSelection'
import { useChatStream } from './hooks/useChatStream'
import { useChatSocket } from './hooks/useChatSocket'
import { useHealthCheck } from './hooks/useHealthCheck'
import './App.css'

let nextMessageId = 0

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

function appendSegment(message: AssistantMessage, segment: MessageSegment): AssistantMessage {
  const lastSegment = message.segments[message.segments.length - 1]
  if (lastSegment?.type === segment.type && segment.type !== 'tool_call') {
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
      messagesToUpdate[messagesToUpdate.length - 1] = { ...lastMessage, isStreaming: false }
    }
    return messagesToUpdate
  }

  if (event.type === 'error') {
    const failedMessage = { ...appendSegment(activeMessage, createTextSegment(event.content)), isStreaming: false }
    if (activeMessage === lastMessage) {
      messagesToUpdate[messagesToUpdate.length - 1] = failedMessage
    } else {
      messagesToUpdate.push(failedMessage)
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
  const [messages, setMessages] = useState<Message[]>([
    createAssistantMessage({ segments: [createTextSegment('Hello! I am the Visualizer assistant. How can I help you today?')] }),
  ])
  const [selectedAgent, setSelectedAgent] = useState<AgentOption>('github copilot')
  const [streamMode] = useState(true)
  const [theme, setTheme] = useState<'light' | 'dark'>('light')
  // Single session ID shared by both SSE and WebSocket hooks so the server
  // sees the same session regardless of which transport is active.
  const sessionIdRef = useRef(generateSessionId())
  const pendingStreamEventsRef = useRef<StreamEvent[]>([])
  const streamFrameRef = useRef<number | null>(null)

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
    pendingStreamEventsRef.current.push(event)
    if (streamFrameRef.current === null) {
      streamFrameRef.current = requestAnimationFrame(flushStreamEvents)
    }
  }

  const { isWaiting: streamWaiting, sendMessage: sendStreamMessage, cancel: cancelStream } = useChatStream({
    onEvent: handleStreamEvent,
    modelType: selectedAgent,
    sessionId: sessionIdRef.current,
  })

  useEffect(() => clearPendingStreamEvents, [])

  // Exposed to MessageComposer so the user can abort a hung or slow request.
  const handleStop = () => {
    clearPendingStreamEvents()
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
    setMessages([createAssistantMessage({ segments: [createTextSegment('Hello! I am the Visualizer assistant. How can I help you today?')] })])
  }

  const handleSend = async (text: string) => {
    setMessages((prev) => [...prev, createUserMessage(text)])
    if (streamMode) {
      await sendStreamMessage(text)
      return
    }
    if (!sendSocketMessage(text)) {
      setMessages((prev) => [...prev, createAssistantMessage({ segments: [createTextSegment('(Not connected to server.)')] })])
    }
  }

  const healthStatus = useHealthCheck()

  const isWaiting = streamMode ? streamWaiting : socketWaiting

  return (
    <div className="chat-container" data-theme={theme}>
      <ChatHeader
        connectionState={connectionState}
        onClearChat={handleClearChat}
        onRefresh={() => window.location.reload()}
        selectedAgent={selectedAgent}
        onSelectAgent={setSelectedAgent}
        isWaiting={isWaiting}
        healthStatus={healthStatus}
        theme={theme}
        onToggleTheme={() => setTheme(t => t === 'light' ? 'dark' : 'light')}
      />
      <MessageList messages={messages} isWaiting={isWaiting} progressText={progressText} />
      <MessageComposer onSend={handleSend} disabled={isWaiting} onStop={streamMode ? handleStop : undefined} isStopping={streamWaiting} />
    </div>
  )
}

export default App
