import { useEffect, useRef } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { Message } from './chatTypes'

type MessageListProps = {
  messages: Message[]
  isWaiting?: boolean
  progressText?: string
}

type SocketTextPayload = {
  type?: unknown
  content?: unknown
}

function normalizeSocketText(rawText: string): string {
  const trimmed = rawText.trim()
  if (!trimmed.startsWith('{') || !trimmed.endsWith('}')) {
    return rawText
  }

  try {
    const parsed = JSON.parse(trimmed) as SocketTextPayload
    if (parsed.type !== 'text') {
      return rawText
    }

    if (typeof parsed.content === 'string') {
      return parsed.content.replace(/\n?<tool_call>\s*$/, '')
    }

    return rawText
  } catch {
    return rawText
  }
}

export function MessageList({ messages, isWaiting = false, progressText = '' }: MessageListProps) {
  const messageListRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const list = messageListRef.current
    if (!list) {
      return
    }

    list.scrollTo({
      top: list.scrollHeight,
      behavior: 'smooth',
    })
  }, [messages, isWaiting])

  return (
    <div ref={messageListRef} className="message-list">
      {messages.map((message) => {
        return (
          <div key={message.id} className={`message ${message.type === 'assistant' ? 'bot' : 'user'}`}>
            {message.type === 'assistant' ? (
              <div className="markdown-content">
                {message.segments.map((segment, index) => {
                  if (segment.type === 'reasoning') {
                    return (
                      <details key={`${message.id}-segment-${index}`} className="reasoning-message" open={message.isStreaming}>
                        <summary>Reasoning</summary>
                        <div>{segment.content}</div>
                      </details>
                    )
                  }
                  if (segment.type === 'tool_call') {
                    return (
                      <div key={`${message.id}-segment-${index}`} className="tool-call-message">
                        Tool call: {segment.content}
                      </div>
                    )
                  }

                  return (
                    <Markdown key={`${message.id}-segment-${index}`} remarkPlugins={[remarkGfm]}>
                      {normalizeSocketText(segment.content)}
                    </Markdown>
                  )
                })}
                {message.isStreaming && <span className="streaming-cursor" aria-label="Assistant is responding" />}
              </div>
            ) : (
              message.text
            )}
          </div>
        )
      })}
      {isWaiting && !messages.some((message) => message.type === 'assistant' && message.isStreaming) && (
        <div className="message bot typing-indicator" aria-label="Assistant is typing">
          {progressText ? (
            <span className="progress-text">{progressText}</span>
          ) : (
            <><span /><span /><span /></>
          )}
        </div>
      )}
    </div>
  )
}
