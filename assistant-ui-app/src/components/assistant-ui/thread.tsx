import {
  ActionBarPrimitive,
  AuiIf,
  ComposerPrimitive,
  MessagePrimitive,
  ThreadPrimitive,
  useAuiState,
  type AssistantState,
} from '@assistant-ui/react'
import {
  ArrowDownIcon,
  ArrowUpIcon,
  CopyIcon,
  MicIcon,
  SquareIcon,
} from 'lucide-react'
import { useEffect, useRef, useState, type FC } from 'react'
import { agentDisplayName } from '@/components/AgentSelection'
import { useVisualizerChatStore } from '@/runtime/VisualizerChatProvider'
import { MarkdownText } from './markdown-text'
import { ToolFallback } from './tool-fallback'
import { ToolTreeControlProvider, useToolTreeControl } from './tool-tree-control'

type BrowserSpeechRecognition = {
  continuous: boolean
  interimResults: boolean
  lang: string
  onresult: ((event: {
    resultIndex: number
    results: ArrayLike<{ 0?: { transcript?: string }; isFinal?: boolean }>
  }) => void) | null
  onerror: (() => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

type SpeechRecognitionCtor = new () => BrowserSpeechRecognition

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | undefined {
  const win = window as Window & {
    SpeechRecognition?: SpeechRecognitionCtor
    webkitSpeechRecognition?: SpeechRecognitionCtor
  }
  return win.SpeechRecognition ?? win.webkitSpeechRecognition
}

const isEmptyThread = (s: AssistantState) => s.thread.messages.length === 0

function threadHasToolCalls(messages: AssistantState['thread']['messages']): boolean {
  return messages.some((message) => {
    if (message.role !== 'assistant' || !Array.isArray(message.content)) return false
    return message.content.some((part) => part.type === 'tool-call')
  })
}

function ToolTreeToolbar() {
  const control = useToolTreeControl()
  const hasToolCalls = useAuiState((s) => threadHasToolCalls(s.thread.messages))
  if (!control || !hasToolCalls) return null

  return (
    <div className="aui-tool-tree-toolbar">
      <button
        type="button"
        className="aui-tool-tree-toolbar-btn"
        onClick={() => control.setAll('collapsed')}
        title="Collapse all tool arguments and results"
      >
        Collapse all
      </button>
      <button
        type="button"
        className="aui-tool-tree-toolbar-btn"
        onClick={() => control.setAll('expanded')}
        title="Expand all tool arguments and results"
      >
        Expand all
      </button>
    </div>
  )
}

function ActivitySpinner() {
  // Pure CSS pulsing dots — more reliable in Qt WebEngine than Lucide SVG animation.
  return (
    <span className="aui-activity-dots" aria-hidden="true">
      <span />
      <span />
      <span />
      <span />
    </span>
  )
}

function formatElapsed(seconds: number): string {
  if (seconds < 60) return `${seconds}s`
  const minutes = Math.floor(seconds / 60)
  const rem = seconds % 60
  return `${minutes}m ${rem.toString().padStart(2, '0')}s`
}

function activityLabelFromMessages(
  messages: AssistantState['thread']['messages'],
  agentLabel: string,
): string {
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    const message = messages[i]
    if (message.role !== 'assistant') continue
    const parts = Array.isArray(message.content) ? message.content : []
    for (let p = parts.length - 1; p >= 0; p -= 1) {
      const part = parts[p]
      if (part.type === 'tool-call') {
        const artifact =
          part.artifact && typeof part.artifact === 'object'
            ? (part.artifact as { progressStatus?: string; progress?: string })
            : undefined
        const running =
          part.status?.type === 'running' ||
          artifact?.progressStatus === 'running' ||
          artifact?.progressStatus === 'pending'
        if (running) {
          if (artifact?.progress) return artifact.progress
          return `Running ${agentLabel || part.toolName}…`
        }
      }
      if (part.type === 'reasoning') return 'Thinking…'
      if (part.type === 'text' && 'text' in part && String(part.text || '').trim()) {
        return 'Responding…'
      }
    }
    break
  }
  return 'Working…'
}

function WorkingStatus() {
  // Prefer our store flag — it is set for the whole SSE/resume lifetime.
  const { isRunning: storeRunning, selectedAgent } = useVisualizerChatStore()
  const threadRunning = useAuiState((s) => s.thread.isRunning)
  const messages = useAuiState((s) => s.thread.messages)
  const isRunning = storeRunning || threadRunning
  const [elapsed, setElapsed] = useState(0)
  const startedAtRef = useRef<number | null>(null)

  useEffect(() => {
    if (!isRunning) {
      startedAtRef.current = null
      setElapsed(0)
      return
    }
    if (startedAtRef.current === null) {
      startedAtRef.current = Date.now()
    }
    const tick = () => {
      if (startedAtRef.current !== null) {
        setElapsed(Math.floor((Date.now() - startedAtRef.current) / 1000))
      }
    }
    tick()
    const id = window.setInterval(tick, 1000)
    return () => window.clearInterval(id)
  }, [isRunning])

  if (!isRunning) return null

  const label = activityLabelFromMessages(messages, agentDisplayName(selectedAgent))

  return (
    <div className="aui-activity" role="status" aria-live="polite">
      <ActivitySpinner />
      <span className="aui-activity-label">{label}</span>
      <span className="aui-activity-elapsed">{formatElapsed(elapsed)}</span>
    </div>
  )
}

export const Thread: FC = () => {
  return (
    <ToolTreeControlProvider>
      <ThreadView />
    </ToolTreeControlProvider>
  )
}

const ThreadView: FC = () => {
  const isEmpty = useAuiState(isEmptyThread)

  return (
    <ThreadPrimitive.Root className="aui-thread-root">
      <ThreadPrimitive.Viewport className="aui-thread-viewport">
        <div className={`aui-thread-inner${isEmpty ? ' is-empty' : ''}`}>
          <AuiIf condition={isEmptyThread}>
            <div className="aui-welcome">How can I help you today?</div>
          </AuiIf>

          <div className="aui-message-list">
            <ToolTreeToolbar />
            <ThreadPrimitive.Messages>{() => <ThreadMessage />}</ThreadPrimitive.Messages>
            {/* In-flow indicator (vite-app style) so Qt sticky footers cannot clip it. */}
            <WorkingStatus />
          </div>

          <ThreadPrimitive.ViewportFooter className="aui-thread-footer">
            <ThreadPrimitive.ScrollToBottom asChild>
              <button type="button" className="aui-scroll-bottom" title="Scroll to bottom">
                <ArrowDownIcon size={16} />
              </button>
            </ThreadPrimitive.ScrollToBottom>
            <Composer />
          </ThreadPrimitive.ViewportFooter>
        </div>
      </ThreadPrimitive.Viewport>
    </ThreadPrimitive.Root>
  )
}

const ThreadMessage: FC = () => {
  const role = useAuiState((s) => s.message.role)
  if (role === 'user') return <UserMessage />
  return <AssistantMessage />
}

const UserMessage: FC = () => {
  return (
    <MessagePrimitive.Root className="aui-user-row">
      <div className="aui-user-bubble">
        <MessagePrimitive.Parts>
          {({ part }) =>
            part.type === 'text' ? <p>{part.text}</p> : null
          }
        </MessagePrimitive.Parts>
      </div>
    </MessagePrimitive.Root>
  )
}

const AssistantMessage: FC = () => {
  return (
    <MessagePrimitive.Root className="aui-assistant-row">
      <div className="aui-assistant-bubble">
        <MessagePrimitive.Parts
          components={{
            Text: MarkdownText,
            tools: { Fallback: ToolFallback },
            Reasoning: ReasoningPart,
          }}
        />
      </div>
      <ActionBarPrimitive.Root hideWhenRunning className="aui-action-bar">
        <ActionBarPrimitive.Copy asChild>
          <button type="button" className="aui-icon-btn" title="Copy">
            <CopyIcon size={14} />
          </button>
        </ActionBarPrimitive.Copy>
      </ActionBarPrimitive.Root>
    </MessagePrimitive.Root>
  )
}

const ReasoningPart: FC = () => {
  const [open, setOpen] = useState(false)
  const reasoning = useAuiState((s) => (s.part.type === 'reasoning' ? s.part : null))
  if (!reasoning) return null
  return (
    <div className="aui-reasoning">
      <button
        type="button"
        className="aui-reasoning-trigger"
        onClick={() => setOpen((value) => !value)}
      >
        Reasoning {open ? '▾' : '▸'}
      </button>
      {open && (
        <div className="aui-reasoning-body">
          <p>{reasoning.text}</p>
        </div>
      )}
    </div>
  )
}

const Composer: FC = () => {
  const { isRunning, cancel, sendText } = useVisualizerChatStore()
  const [recording, setRecording] = useState(false)
  const [unsupported, setUnsupported] = useState(false)
  const [liveTranscript, setLiveTranscript] = useState('')
  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null)
  const accumulatedRef = useRef('')

  useEffect(() => {
    const Ctor = getSpeechRecognitionCtor()
    if (!Ctor) {
      setUnsupported(true)
      return
    }

    const recognition = new Ctor()
    recognition.continuous = true
    recognition.interimResults = true
    recognition.lang = 'en-US'
    recognition.onresult = (event) => {
      let interim = ''
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i]
        const segment = result?.[0]?.transcript ?? ''
        if (result?.isFinal) {
          accumulatedRef.current = `${accumulatedRef.current} ${segment}`.trim()
        } else {
          interim = segment
        }
      }
      setLiveTranscript(
        interim ? `${accumulatedRef.current} ${interim}`.trim() : accumulatedRef.current,
      )
    }
    recognition.onerror = () => {
      accumulatedRef.current = ''
      setLiveTranscript('')
      setRecording(false)
    }
    recognition.onend = () => {
      const transcript = accumulatedRef.current.trim()
      accumulatedRef.current = ''
      setLiveTranscript('')
      setRecording(false)
      if (transcript) {
        void sendText(transcript)
      }
    }
    recognitionRef.current = recognition
    return () => recognition.abort()
  }, [sendText])

  const toggleMic = () => {
    const recognition = recognitionRef.current
    if (!recognition || isRunning) return
    if (recording) {
      recognition.stop()
      setRecording(false)
    } else {
      accumulatedRef.current = ''
      setLiveTranscript('')
      recognition.start()
      setRecording(true)
    }
  }

  return (
    <ComposerPrimitive.Root className="aui-composer">
      {recording ? (
        <div className="aui-composer-listening">{liveTranscript || 'Listening…'}</div>
      ) : (
        <ComposerPrimitive.Input
          rows={1}
          placeholder={isRunning ? 'Waiting for response…' : 'Type a message…'}
          className="aui-composer-input"
          disabled={isRunning}
        />
      )}
      <div className="aui-composer-actions">
        {!unsupported && (
          <button
            type="button"
            className={`aui-mic-btn${recording ? ' is-recording' : ''}`}
            onClick={toggleMic}
            disabled={isRunning}
            title={recording ? 'Stop recording' : 'Speak a message'}
          >
            {recording ? <SquareIcon size={16} /> : <MicIcon size={16} />}
          </button>
        )}
        {isRunning ? (
          <button type="button" className="aui-stop-btn" onClick={cancel} title="Stop response">
            <SquareIcon size={14} />
            Stop
          </button>
        ) : (
          <ComposerPrimitive.Send asChild>
            <button type="button" className="aui-send-btn" title="Send" disabled={recording}>
              <ArrowUpIcon size={16} />
            </button>
          </ComposerPrimitive.Send>
        )}
      </div>
    </ComposerPrimitive.Root>
  )
}
