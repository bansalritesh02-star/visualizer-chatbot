import { useEffect, useRef, useState } from 'react'

type MessageComposerProps = {
  onSend: (text: string) => void
  disabled?: boolean
}

declare global {
  interface Window {
    SpeechRecognition: typeof SpeechRecognition
    webkitSpeechRecognition: typeof SpeechRecognition
  }
}

type RecordingState = 'idle' | 'recording' | 'unsupported'

export function MessageComposer({ onSend, disabled = false }: MessageComposerProps) {
  const [text, setText] = useState('')
  const [recordingState, setRecordingState] = useState<RecordingState>('idle')
  // false = auto-send after speech, true = populate input for editing first
  const [reviewMode, setReviewMode] = useState(false)
  const recognitionRef = useRef<SpeechRecognition | null>(null)

  useEffect(() => {
    const SpeechRecognitionCtor = window.SpeechRecognition ?? window.webkitSpeechRecognition
    if (!SpeechRecognitionCtor) {
      setRecordingState('unsupported')
      return
    }

    const recognition = new SpeechRecognitionCtor()
    recognition.continuous = false
    recognition.interimResults = false
    recognition.lang = 'en-US'

    recognition.onresult = (event) => {
      const transcript = event.results[0]?.[0]?.transcript?.trim()
      if (transcript) {
        if (reviewModeRef.current) {
          setText(transcript)
        } else {
          onSend(transcript)
        }
      }
      setRecordingState('idle')
    }

    recognition.onerror = () => setRecordingState('idle')
    recognition.onend = () => setRecordingState('idle')

    recognitionRef.current = recognition
    return () => { recognition.abort() }
  }, [onSend])

  // Keep a ref so the onresult closure always sees the latest value
  const reviewModeRef = useRef(reviewMode)
  useEffect(() => { reviewModeRef.current = reviewMode }, [reviewMode])

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const trimmed = text.trim()
    if (!trimmed || disabled) return
    onSend(trimmed)
    setText('')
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

  const reviewToggleTitle = reviewMode
    ? 'Review mode: speech goes to text box (click to switch to auto-send)'
    : 'Auto-send mode: speech sends immediately (click to switch to review mode)'

  return (
    <form className="message-input-container" onSubmit={handleSubmit}>
      <div className="message-input-row">
        <input
          type="text"
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder={
            recordingState === 'recording'
              ? reviewMode ? 'Listening — transcript will appear here...' : 'Listening...'
              : disabled
                ? 'Waiting for response...'
                : 'Type a message...'
          }
          disabled={disabled || (recordingState === 'recording' && !reviewMode)}
        />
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
            <button
              type="button"
              className={`review-toggle-btn${reviewMode ? ' active' : ''}`}
              onClick={() => setReviewMode((v) => !v)}
              title={reviewToggleTitle}
              aria-label={reviewToggleTitle}
              aria-pressed={reviewMode}
            >
              {reviewMode ? '✏️' : '⚡'}
            </button>
          </>
        )}
        <button type="submit" disabled={disabled || !text.trim() || recordingState === 'recording'}>
          {disabled ? 'Waiting…' : 'Send'}
        </button>
      </div>
    </form>
  )
}
