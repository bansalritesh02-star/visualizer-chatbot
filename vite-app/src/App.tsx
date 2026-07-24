import { useEffect, useState } from 'react'
import { ChatHeader } from './components/ChatHeader'
import { MessageComposer } from './components/MessageComposer.tsx'
import { MessageList } from './components/MessageList.tsx'
import type { AssistantMessage, Message, MessageSegment, StreamEvent } from './components/chatTypes'
import type { ModelOption } from './components/ModelSelection'
import { useChatStream } from './hooks/useChatStream'
import { useChatSocket } from './hooks/useChatSocket'
import './App.css'

let nextMessageId = 0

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

function App() {
  const [messages, setMessages] = useState<Message[]>([
    createAssistantMessage({ segments: [createTextSegment('Hello! I am the Visualizer assistant. How can I help you today?')] }),
  ])
  const [selectedModel, setSelectedModel] = useState<ModelOption>('github copilot')
  const [streamMode, setStreamMode] = useState(false)

  const { connectionState, isWaiting: socketWaiting, progressText, connect, disconnect, sendMessage: sendSocketMessage } = useChatSocket({
    onBotMessage: (text) => {
      setMessages((prev) => [...prev, createAssistantMessage({ segments: [createTextSegment(text)] })])
    },
    modelType: selectedModel,
  })

  const handleStreamEvent = (event: StreamEvent) => {
    setMessages((previousMessages) => {
      const messagesToUpdate = [...previousMessages]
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
    })
  }

  const { isWaiting: streamWaiting, sendMessage: sendStreamMessage, cancel: cancelStream } = useChatStream({
    onEvent: handleStreamEvent,
    modelType: selectedModel,
  })

  useEffect(() => {
    if (streamMode) {
      disconnect()
    } else {
      connect()
    }
  }, [connect, disconnect, streamMode])

  const handleClearChat = () => {
    cancelStream()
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

  const isWaiting = streamMode ? streamWaiting : socketWaiting

  return (
    <div className="chat-container">
      <ChatHeader
        connectionState={connectionState}
        onConnect={connect}
        onDisconnect={disconnect}
        onClearChat={handleClearChat}
        selectedModel={selectedModel}
        onSelectModel={setSelectedModel}
        streamMode={streamMode}
        onStreamModeChange={setStreamMode}
        isWaiting={isWaiting}
      />
      <MessageList messages={messages} isWaiting={isWaiting} progressText={progressText} />
      <MessageComposer onSend={handleSend} disabled={isWaiting} />
    </div>
  )
}

export default App
