import { memo, useLayoutEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { AssistantMessage, Message } from './chatTypes'

const MemoizedMarkdown = memo(function MemoizedMarkdown({ content }: { content: string }) {
  return <Markdown remarkPlugins={[remarkGfm]}>{content}</Markdown>
})

type MessageListProps = {
  messages: Message[]
  isWaiting?: boolean
  progressText?: string
}

function extractPlainText(message: AssistantMessage): string {
  return message.segments
    .filter((s) => s.type === 'text' || s.type === 'error')
    .map((s) => s.content)
    .join('\n')
}

function CopyButton({ message }: { message: AssistantMessage }) {
  const [copied, setCopied] = useState(false)

  const handleCopy = () => {
    const text = extractPlainText(message)
    navigator.clipboard.writeText(text).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    }).catch(() => { /* clipboard unavailable */ })
  }

  return (
    <button
      type="button"
      className="copy-btn"
      onClick={handleCopy}
      title="Copy response"
      aria-label="Copy response"
    >
      {copied ? '✓' : '⎘'}
    </button>
  )
}

export function MessageList({ messages, isWaiting = false, progressText = '' }: MessageListProps) {
  const messageListRef = useRef<HTMLDivElement>(null)
  const followLatestRef = useRef(true)
  const scrollFrameRef = useRef<number | null>(null)

  useLayoutEffect(() => {
    const list = messageListRef.current
    if (!list || !followLatestRef.current) return
    if (scrollFrameRef.current !== null) {
      cancelAnimationFrame(scrollFrameRef.current)
    }
    scrollFrameRef.current = requestAnimationFrame(() => {
      list.scrollTop = list.scrollHeight
      scrollFrameRef.current = null
    })
  }, [messages, isWaiting])

  const handleScroll = () => {
    const list = messageListRef.current
    if (!list) return
    followLatestRef.current = list.scrollHeight - list.scrollTop - list.clientHeight < 32
  }

  return (
    <div ref={messageListRef} className="message-list" onScroll={handleScroll}>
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
                  if (segment.type === 'error') {
                    return (
                      <div key={`${message.id}-segment-${index}`} className="message-error">
                        ⚠ {segment.content}
                      </div>
                    )
                  }

                  return (
                    <MemoizedMarkdown key={`${message.id}-segment-${index}`} content={segment.content} />
                  )
                })}
                {message.isStreaming && <span className="streaming-cursor" aria-label="Assistant is responding" />}
                {!message.isStreaming && <CopyButton message={message} />}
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
