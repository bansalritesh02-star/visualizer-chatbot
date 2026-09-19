import { memo, useLayoutEffect, useRef } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { Message } from './chatTypes'

const MemoizedMarkdown = memo(function MemoizedMarkdown({ content }: { content: string }) {
  return <Markdown remarkPlugins={[remarkGfm]}>{content}</Markdown>
})

type MessageListProps = {
  messages: Message[]
  isWaiting?: boolean
  progressText?: string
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
                      <details key={`${message.id}-segment-${index}`} className="tool-call-message" open={false}>
                        <summary>
                          {segment.status === 'pending' ? 'Running tool: ' : 'Tool call: '}
                          {segment.toolName}
                        </summary>
                        {segment.input !== undefined && (
                          <pre>{JSON.stringify(segment.input, null, 2)}</pre>
                        )}
                        {segment.status === 'done' && segment.output !== undefined && (
                          <pre>{JSON.stringify(segment.output, null, 2)}</pre>
                        )}
                      </details>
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
