import { useMemo, useState } from 'react'
import type { PermissionRequestPayload } from './chatTypes'

type PermissionAction = 'approve_once' | 'approve_all' | 'deny'

type AskUserQuestionOption = {
  label: string
  description?: string
}

type AskUserQuestionItem = {
  question: string
  header?: string
  options?: AskUserQuestionOption[]
  multiSelect?: boolean
}

type PermissionPromptProps = {
  request: PermissionRequestPayload
  queuedCount: number
  onRespond: (
    requestId: string,
    action: PermissionAction,
    feedback?: string,
    answers?: Record<string, string | string[]>,
  ) => void
}

function describeKind(kind: string): string {
  switch (kind) {
    case 'shell':
      return 'Run a shell command'
    case 'write':
      return 'Write to a file'
    case 'read':
      return 'Read a file or directory'
    case 'url':
      return 'Access a URL'
    case 'mcp':
      return 'Call an external tool'
    case 'memory':
      return 'Store/update a memory'
    case 'tool':
      return 'Run a tool'
    case 'ask_user_question':
      return 'Agent has a question'
    default:
      return 'Perform an action'
  }
}

function PermissionDetails({ request }: { request: PermissionRequestPayload }) {
  switch (request.kind) {
    case 'shell':
      return (
        <>
          <pre className="permission-command">{request.fullCommandText}</pre>
          {request.warning && <div className="permission-warning">⚠ {request.warning}</div>}
        </>
      )
    case 'write':
      return (
        <>
          <div className="permission-file-name">{request.fileName}</div>
          {request.diff && <pre className="permission-diff">{request.diff}</pre>}
        </>
      )
    case 'read':
      return <div className="permission-file-name">{request.path}</div>
    case 'url':
      return <div className="permission-file-name">{request.url}</div>
    case 'mcp':
      return (
        <div className="permission-file-name">
          {request.serverName ? `${request.serverName} → ` : ''}
          {request.toolTitle || request.toolName}
        </div>
      )
    default: {
      const isShellTool = request.kind === 'tool' &&
        /(^|[_\s])(bash|shell|terminal|command)([_\s]|$)/i.test(request.tool_name || '')
      const command = request.tool_input?.command ?? request.tool_input?.fullCommandText
      if (isShellTool && typeof command === 'string') {
        return (
          <>
            <div className="permission-file-name">{request.tool_name}</div>
            <pre className="permission-command">{command}</pre>
          </>
        )
      }
      return <pre className="permission-command">{JSON.stringify(request, null, 2)}</pre>
    }
  }
}

function AskUserQuestionPrompt({
  request,
  queuedCount,
  onRespond,
}: PermissionPromptProps) {
  const questions = useMemo(() => {
    const raw = (request.questions ?? request.tool_input?.questions) as unknown
    return Array.isArray(raw) ? (raw as AskUserQuestionItem[]) : []
  }, [request])

  const [selections, setSelections] = useState<Record<string, string[]>>(() => {
    const initial: Record<string, string[]> = {}
    for (const item of questions) {
      if (item?.question) {
        initial[item.question] = []
      }
    }
    return initial
  })
  const [customAnswers, setCustomAnswers] = useState<Record<string, string>>(() => {
    const initial: Record<string, string> = {}
    for (const item of questions) {
      if (item?.question) {
        initial[item.question] = ''
      }
    }
    return initial
  })

  const allAnswered = questions.every((item) => {
    if (!item?.question) {
      return true
    }
    const custom = (customAnswers[item.question] || '').trim()
    if (custom) {
      return true
    }
    return (selections[item.question] || []).length > 0
  })

  const toggleOption = (question: string, label: string, multiSelect: boolean) => {
    setCustomAnswers((prev) => ({ ...prev, [question]: '' }))
    setSelections((prev) => {
      const current = prev[question] || []
      if (multiSelect) {
        const next = current.includes(label)
          ? current.filter((value) => value !== label)
          : [...current, label]
        return { ...prev, [question]: next }
      }
      return { ...prev, [question]: [label] }
    })
  }

  const setCustomAnswer = (question: string, value: string, multiSelect: boolean) => {
    setCustomAnswers((prev) => ({ ...prev, [question]: value }))
    if (!multiSelect && value.trim()) {
      setSelections((prev) => ({ ...prev, [question]: [] }))
    }
  }

  const submit = () => {
    const answers: Record<string, string | string[]> = {}
    for (const item of questions) {
      if (!item?.question) {
        continue
      }
      const custom = (customAnswers[item.question] || '').trim()
      const selected = selections[item.question] || []
      if (item.multiSelect) {
        answers[item.question] = custom ? [...selected, custom] : selected
      } else if (custom) {
        answers[item.question] = custom
      } else {
        answers[item.question] = selected[0] || ''
      }
    }
    onRespond(request.request_id, 'approve_once', undefined, answers)
  }

  return (
    <div className="permission-prompt" role="alertdialog" aria-live="assertive">
      <div className="permission-prompt-header">
        <span className="permission-prompt-title">{describeKind(request.kind)}</span>
        {queuedCount > 0 && <span className="permission-queue-count">+{queuedCount} more waiting</span>}
      </div>
      {request.intention && <div className="permission-intention">{request.intention}</div>}
      <div className="permission-questions">
        {questions.map((item) => {
          const key = item.question
          const selected = selections[key] || []
          const custom = customAnswers[key] || ''
          const customSelected = custom.trim().length > 0
          return (
            <div key={key} className="permission-question">
              {item.header && <div className="permission-question-header">{item.header}</div>}
              <div className="permission-question-text">{item.question}</div>
              <div className="permission-options">
                {(item.options || []).map((option) => {
                  const isSelected = selected.includes(option.label)
                  return (
                    <button
                      key={option.label}
                      type="button"
                      className={`permission-option${isSelected ? ' permission-option-selected' : ''}`}
                      onClick={() => toggleOption(key, option.label, Boolean(item.multiSelect))}
                    >
                      <div className="permission-option-label">{option.label}</div>
                      {option.description && (
                        <div className="permission-option-description">{option.description}</div>
                      )}
                    </button>
                  )
                })}
                <label
                  className={`permission-option permission-option-custom${
                    customSelected ? ' permission-option-selected' : ''
                  }`}
                >
                  <div className="permission-option-label">Other</div>
                  <div className="permission-option-description">
                    Type an answer that is not listed above
                  </div>
                  <input
                    type="text"
                    className="permission-option-input"
                    value={custom}
                    placeholder="Enter your own answer…"
                    onChange={(event) =>
                      setCustomAnswer(key, event.target.value, Boolean(item.multiSelect))
                    }
                  />
                </label>
              </div>
            </div>
          )
        })}
      </div>
      <div className="permission-actions">
        <button
          type="button"
          className="permission-btn permission-btn-deny"
          onClick={() => onRespond(request.request_id, 'deny')}
        >
          Cancel
        </button>
        <button
          type="button"
          className="permission-btn permission-btn-approve"
          disabled={!allAnswered || questions.length === 0}
          onClick={submit}
        >
          Submit
        </button>
      </div>
    </div>
  )
}

export function PermissionPrompt({ request, queuedCount, onRespond }: PermissionPromptProps) {
  if (
    request.kind === 'ask_user_question' ||
    request.tool_name === 'AskUserQuestion' ||
    request.tool_name === 'ask_user' ||
    request.tool_name === 'mcp_elicitation'
  ) {
    return (
      <AskUserQuestionPrompt
        request={request}
        queuedCount={queuedCount}
        onRespond={onRespond}
      />
    )
  }

  return (
    <div className="permission-prompt" role="alertdialog" aria-live="assertive">
      <div className="permission-prompt-header">
        <span className="permission-prompt-title">{describeKind(request.kind)}</span>
        {queuedCount > 0 && <span className="permission-queue-count">+{queuedCount} more waiting</span>}
      </div>
      {request.intention && <div className="permission-intention">{request.intention}</div>}
      <PermissionDetails request={request} />
      <div className="permission-actions">
        <button
          type="button"
          className="permission-btn permission-btn-deny"
          onClick={() => onRespond(request.request_id, 'deny')}
        >
          Deny
        </button>
        <button
          type="button"
          className="permission-btn permission-btn-approve-all"
          onClick={() => onRespond(request.request_id, 'approve_all')}
        >
          Allow All (this session)
        </button>
        <button
          type="button"
          className="permission-btn permission-btn-approve"
          onClick={() => onRespond(request.request_id, 'approve_once')}
        >
          Approve Once
        </button>
      </div>
    </div>
  )
}
