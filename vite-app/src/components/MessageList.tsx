import { memo, useEffect, useLayoutEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { AssistantMessage, Message, ToolCallSegment } from './chatTypes'

type ToolTreeMode = 'auto' | 'collapsed' | 'expanded'

const MemoizedMarkdown = memo(function MemoizedMarkdown({ content }: { content: string }) {
  return <Markdown remarkPlugins={[remarkGfm]}>{content}</Markdown>
})

function formatToolValue(value: unknown): string {
  if (value === undefined || value === null) return ''
  if (typeof value === 'string') return value
  if (Array.isArray(value)) {
    return value.map(formatToolValue).filter(Boolean).join('\n')
  }
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}

function shellCommand(segment: ToolCallSegment): string | undefined {
  if (!/(^|[_\s])(bash|shell|terminal|command)([_\s]|$)/i.test(segment.toolName)) {
    return undefined
  }
  if (!segment.input || typeof segment.input !== 'object') {
    return typeof segment.input === 'string' ? segment.input : undefined
  }
  const input = segment.input as Record<string, unknown>
  const command = input.command ?? input.fullCommandText ?? input.cmd
  return typeof command === 'string' ? command : undefined
}

function copyWithExecCommand(text: string): boolean {
  const textarea = document.createElement('textarea')
  textarea.value = text
  textarea.setAttribute('readonly', '')
  textarea.style.position = 'fixed'
  textarea.style.left = '-9999px'
  document.body.appendChild(textarea)
  textarea.select()
  let copied = false
  try {
    copied = document.execCommand('copy')
  } catch {
    copied = false
  }
  textarea.remove()
  return copied
}

async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // Qt WebEngine often blocks the async clipboard API; fall through.
  }
  return copyWithExecCommand(text)
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false)
  const timerRef = useRef<number | null>(null)

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current)
      }
    }
  }, [])

  if (!text) return null

  return (
    <button
      type="button"
      className={`tool-copy-btn${copied ? ' tool-copy-btn--copied' : ''}`}
      onClick={(event) => {
        event.preventDefault()
        event.stopPropagation()
        void copyText(text).then((ok) => {
          if (!ok) return
          setCopied(true)
          if (timerRef.current !== null) {
            window.clearTimeout(timerRef.current)
          }
          timerRef.current = window.setTimeout(() => setCopied(false), 1500)
        })
      }}
      title={copied ? 'Copied' : `Copy ${label}`}
      aria-label={copied ? `${label} copied` : `Copy ${label}`}
    >
      {copied ? 'Copied' : 'Copy'}
    </button>
  )
}

function toolCardHasTrees(segment: ToolCallSegment): boolean {
  const inputText = formatToolValue(segment.input)
  const outputText = formatToolValue(segment.output)
  const errorText = formatToolValue(segment.error)
  return Boolean((inputText && inputText !== '{}') || outputText || errorText)
}

function hasCollapsibleToolTrees(messages: Message[]): boolean {
  return messages.some(
    (message) =>
      message.type === 'assistant' &&
      message.segments.some((segment) => segment.type === 'tool_call' && toolCardHasTrees(segment)),
  )
}

function ToolCallCard({
  segment,
  treeMode,
  treeModeNonce,
}: {
  segment: ToolCallSegment
  treeMode: ToolTreeMode
  treeModeNonce: number
}) {
  const isRunning = segment.status === 'running' || segment.status === 'pending'
  const failed = segment.status === 'error' || segment.status === 'failed'
  const command = shellCommand(segment)
  const inputText = formatToolValue(segment.input)
  const outputText = formatToolValue(segment.output)
  const errorText = formatToolValue(segment.error)
  const [argsOpen, setArgsOpen] = useState(() =>
    treeMode === 'collapsed' ? false : treeMode === 'expanded' ? true : !command,
  )
  const [outputOpen, setOutputOpen] = useState(() => treeMode !== 'collapsed')

  useEffect(() => {
    if (treeMode === 'collapsed') {
      setArgsOpen(false)
      setOutputOpen(false)
    } else if (treeMode === 'expanded') {
      setArgsOpen(true)
      setOutputOpen(true)
    }
  }, [treeMode, treeModeNonce])

  return (
    <div className={`tool-call-card ${failed ? 'tool-call-card--error' : ''}`}>
      <div className="tool-call-header">
        <span className={`tool-status-icon tool-status-icon--${isRunning ? 'running' : failed ? 'error' : 'completed'}`} />
        <span className="tool-call-title">{segment.title || segment.toolName}</span>
        <span className="tool-call-status">{isRunning ? 'Running' : failed ? 'Failed' : 'Done'}</span>
      </div>
      {segment.progress && <div className="tool-call-progress">{segment.progress}</div>}
      {command && (
        <div className="tool-section">
          <div className="tool-section-heading">
            <div className="tool-section-label">Command</div>
            <CopyButton text={command} label="command" />
          </div>
          <pre className="tool-command"><code>{command}</code></pre>
        </div>
      )}
      {inputText && inputText !== '{}' && (
        <details
          className="tool-details"
          open={argsOpen}
          onToggle={(event) => setArgsOpen(event.currentTarget.open)}
        >
          <summary>
            <span>Arguments</span>
            <CopyButton text={inputText} label="arguments" />
          </summary>
          <pre><code>{inputText}</code></pre>
        </details>
      )}
      {(outputText || errorText) && (
        <details
          className="tool-details tool-output"
          open={outputOpen}
          onToggle={(event) => setOutputOpen(event.currentTarget.open)}
        >
          <summary>
            <span>{failed ? 'Error output' : 'Output'}</span>
            <CopyButton text={errorText || outputText} label={failed ? 'error output' : 'output'} />
          </summary>
          <pre><code>{errorText || outputText}</code></pre>
        </details>
      )}
    </div>
  )
}

function StreamingDots() {
  return (
    <span className="streaming-dots" aria-hidden="true">
      <span />
      <span />
      <span />
    </span>
  )
}

// Describes what the assistant is doing right now so the wait has context
// instead of an anonymous blinking caret.
function streamingLabel(message: AssistantMessage, agentLabel: string): string {
  for (let index = message.segments.length - 1; index >= 0; index -= 1) {
    const segment = message.segments[index]
    if (segment.type === 'tool_call' && (segment.status === 'running' || segment.status === 'pending')) {
      return `Running ${agentLabel || segment.title || segment.toolName}…`
    }
  }

  const lastSegment = message.segments[message.segments.length - 1]
  if (lastSegment?.type === 'reasoning') {
    return 'Thinking…'
  }
  if (lastSegment?.type === 'text' && lastSegment.content.trim()) {
    return 'Responding…'
  }
  return 'Working…'
}

function StreamingIndicator({ label }: { label: string }) {
  return (
    <div className="streaming-indicator" role="status" aria-live="polite">
      <StreamingDots />
      <span className="streaming-indicator-label">{label}</span>
    </div>
  )
}

type MessageListProps = {
  messages: Message[]
  isWaiting?: boolean
  progressText?: string
  agentLabel?: string
}

export function MessageList({ messages, isWaiting = false, progressText = '', agentLabel = '' }: MessageListProps) {
  const messageListRef = useRef<HTMLDivElement>(null)
  const followLatestRef = useRef(true)
  const scrollFrameRef = useRef<number | null>(null)
  const [treeMode, setTreeMode] = useState<ToolTreeMode>('auto')
  const [treeModeNonce, setTreeModeNonce] = useState(0)
  // Mirrors followLatestRef so pausing auto-scroll can surface the jump control.
  // Only flips on the edges, so streaming tokens still avoid a re-render.
  const [isFollowingLatest, setIsFollowingLatest] = useState(true)
  const showTreeToolbar = hasCollapsibleToolTrees(messages)
  const hasLiveOutput =
    isWaiting || messages.some((message) => message.type === 'assistant' && message.isStreaming)

  const setAllToolTrees = (mode: ToolTreeMode) => {
    setTreeMode(mode)
    setTreeModeNonce((nonce) => nonce + 1)
  }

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

  const setFollowLatest = (following: boolean) => {
    followLatestRef.current = following
    setIsFollowingLatest((previous) => (previous === following ? previous : following))
  }

  const handleScroll = () => {
    const list = messageListRef.current
    if (!list) return
    setFollowLatest(list.scrollHeight - list.scrollTop - list.clientHeight < 32)
  }

  const jumpToLatest = () => {
    const list = messageListRef.current
    if (!list) return
    setFollowLatest(true)
    list.scrollTop = list.scrollHeight
  }

  return (
    <div className="message-list-viewport">
      <div ref={messageListRef} className="message-list" onScroll={handleScroll}>
        {showTreeToolbar && (
          <div className="tool-tree-toolbar">
            <button
              type="button"
              className="tool-tree-toolbar-btn"
              onClick={() => setAllToolTrees('collapsed')}
              title="Collapse all Arguments and Output trees"
            >
              Collapse all
            </button>
            <button
              type="button"
              className="tool-tree-toolbar-btn"
              onClick={() => setAllToolTrees('expanded')}
              title="Expand all Arguments and Output trees"
            >
              Expand all
            </button>
          </div>
        )}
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
                        <ToolCallCard
                          key={`${message.id}-segment-${index}`}
                          segment={segment}
                          treeMode={treeMode}
                          treeModeNonce={treeModeNonce}
                        />
                      )
                    }
                    if (segment.type === 'status') {
                      return message.isStreaming && message.segments.every((item) => item.type === 'status') ? (
                        <div key={`${message.id}-segment-${index}`} className="assistant-status" role="status" aria-live="polite">
                          <span className="assistant-status-spinner" />
                          <span className="streaming-indicator-label">{segment.content}</span>
                        </div>
                      ) : null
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
                  {/* A status-only message already renders its own spinner row. */}
                  {message.isStreaming && !message.segments.every((segment) => segment.type === 'status') && (
                    <StreamingIndicator label={streamingLabel(message, agentLabel)} />
                  )}
                </div>
              ) : (
                message.text
              )}
            </div>
          )
        })}
        {isWaiting && !messages.some((message) => message.type === 'assistant' && message.isStreaming) && (
          <div className="message bot typing-indicator" role="status" aria-live="polite">
            <StreamingDots />
            <span className="progress-text">{progressText || 'Working…'}</span>
          </div>
        )}
      </div>
      {!isFollowingLatest && (
        <button
          type="button"
          className={`jump-latest-btn${hasLiveOutput ? ' jump-latest-btn--live' : ''}`}
          onClick={jumpToLatest}
          title="Scroll to the latest output"
        >
          <span aria-hidden="true">↓</span>
          {hasLiveOutput ? 'New output below' : 'Jump to latest'}
        </button>
      )}
    </div>
  )
}
