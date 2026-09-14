import { useEffect, useLayoutEffect, useRef, useState } from 'react'

type MessageComposerProps = {
  onSend: (text: string) => void
  disabled?: boolean
  /** Called when the user clicks Stop to abort an in-flight request. Only provided in SSE stream mode. */
  onStop?: () => void
  /** True while a stream is in flight — used to show the Stop button. */
  isStopping?: boolean
}

interface SpeechRecognitionEvent extends Event {
  resultIndex: number
  results: SpeechRecognitionResultList
}

interface SpeechRecognition extends EventTarget {
  continuous: boolean
  interimResults: boolean
  lang: string
  onresult: ((event: SpeechRecognitionEvent) => void) | null
  onerror: (() => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

declare global {
  interface Window {
    SpeechRecognition: { new (): SpeechRecognition }
    webkitSpeechRecognition: { new (): SpeechRecognition }
  }
}

type RecordingState = 'idle' | 'recording' | 'unsupported'

export function MessageComposer({ onSend, disabled = false, onStop, isStopping = false }: MessageComposerProps) {
  const [text, setText] = useState('')
  const [recordingState, setRecordingState] = useState<RecordingState>('idle')
  const recognitionRef = useRef<SpeechRecognition | null>(null)
  const accumulatedTranscriptRef = useRef('')
  const [liveTranscript, setLiveTranscript] = useState('')
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // Auto-resize the textarea to fit content, capped at ~6 lines via CSS max-height.
  // Skip measuring when empty: the long placeholder can wrap onto two lines in the
  // narrow box and scrollHeight would pick that up, locking in a doubled height.
  useLayoutEffect(() => {
    const el = textareaRef.current
    if (!el) return
    if (!text) {
      el.style.height = ''
      return
    }
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight}px`
  }, [text])

  // Return focus to the input once the response finishes (disabled goes false).
  const wasDisabledRef = useRef(disabled)
  useEffect(() => {
    if (wasDisabledRef.current && !disabled) {
      textareaRef.current?.focus()
    }
    wasDisabledRef.current = disabled
  }, [disabled])

  useEffect(() => {
    const SpeechRecognitionCtor = window.SpeechRecognition ?? window.webkitSpeechRecognition
    if (!SpeechRecognitionCtor) {
      setRecordingState('unsupported')
      return
    }

    const recognition = new SpeechRecognitionCtor()
    recognition.continuous = true
    recognition.interimResults = true
    recognition.lang = 'en-US'

    recognition.onresult = (event: SpeechRecognitionEvent) => {
      let interim = ''
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const segment = event.results[i][0]?.transcript ?? ''
        if (event.results[i].isFinal) {
          accumulatedTranscriptRef.current =
            (accumulatedTranscriptRef.current + ' ' + segment).trim()
        } else {
          interim = segment
        }
      }
      setLiveTranscript(
        interim
          ? (accumulatedTranscriptRef.current + ' ' + interim).trim()
          : accumulatedTranscriptRef.current
      )
    }

    recognition.onerror = () => {
      accumulatedTranscriptRef.current = ''
      setLiveTranscript('')
      setRecordingState('idle')
    }
    recognition.onend = () => {
      const transcript = accumulatedTranscriptRef.current
      accumulatedTranscriptRef.current = ''
      setLiveTranscript('')
      if (transcript) {
        setText(transcript)
      }
      setRecordingState('idle')
    }

    recognitionRef.current = recognition
    return () => { recognition.abort() }
  }, [onSend])

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const trimmed = text.trim()
    if (!trimmed || disabled) return
    onSend(trimmed)
    setText('')
  }

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    // Enter alone submits; Shift+Enter inserts a newline.
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      const trimmed = text.trim()
      if (!trimmed || disabled) return
      onSend(trimmed)
      setText('')
    }
  }

  const handleMicClick = () => {
    const recognition = recognitionRef.current
    if (!recognition || disabled) return

    if (recordingState === 'recording') {
      recognition.stop()
      setRecordingState('idle')
    } else {
      recognition.start()
      setRecordingState('recording')
    }
  }

  const micTitle =
    recordingState === 'unsupported'
      ? 'Speech recognition not supported in this browser'
      : recordingState === 'recording'
        ? 'Stop recording'
        : 'Speak a message'

  return (
    <form className="message-input-container" onSubmit={handleSubmit}>
      <div className="message-input-row">
        <textarea
          ref={textareaRef}
          rows={1}
          value={recordingState === 'recording' ? liveTranscript : text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={
            recordingState === 'recording'
              ? 'Listening...'
              : disabled
                ? 'Waiting for response...'
                : 'Type a message… (Shift+Enter for newline)'
          }
          readOnly={recordingState === 'recording'}
          disabled={disabled}
        />
        {text && (
          <button
            type="button"
            className="clear-input-btn"
            onClick={() => setText('')}
            title="Clear input"
            aria-label="Clear input"
          >
            ✕
          </button>
        )}
        {recordingState !== 'unsupported' && (
          <>
            <button
              type="button"
              className={`mic-btn${recordingState === 'recording' ? ' recording' : ''}`}
              onClick={handleMicClick}
              disabled={disabled}
              title={micTitle}
              aria-label={micTitle}
            >
              {recordingState === 'recording' ? '⏹' : '🎤'}
            </button>
          </>
        )}
        {/* Show Stop button while a stream is in-flight so the user can abort a hung request. */}
        {isStopping && onStop ? (
          <button
            type="button"
            className="stop-btn"
            onClick={onStop}
            title="Stop response"
            aria-label="Stop response"
          >
            ⏹ Stop
          </button>
        ) : (
          <button type="submit" disabled={disabled || !text.trim() || recordingState === 'recording'}>
            Send
          </button>
        )}
      </div>
    </form>
  )
}
