import { useMemo, useState } from 'react'
import type { PermissionAction, PermissionRequestPayload } from '../runtime/types'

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
          <pre className="aui-permission-pre">{request.fullCommandText}</pre>
          {request.warning && <div style={{ color: '#dd7400', fontSize: 13 }}>⚠ {request.warning}</div>}
        </>
      )
    case 'write':
      return (
        <>
          <div style={{ fontWeight: 500, fontSize: 13 }}>{request.fileName}</div>
          {request.diff && <pre className="aui-permission-pre">{request.diff}</pre>}
        </>
      )
    case 'read':
      return <div style={{ fontWeight: 500, fontSize: 13 }}>{request.path}</div>
    case 'url':
      return <div style={{ fontWeight: 500, fontSize: 13 }}>{request.url}</div>
    case 'mcp':
      return (
        <div style={{ fontWeight: 500, fontSize: 13 }}>
          {request.serverName ? `${request.serverName} → ` : ''}
          {request.toolTitle || request.toolName}
        </div>
      )
    default: {
      const isShellTool =
        request.kind === 'tool' &&
        /(^|[_\s])(bash|shell|terminal|command)([_\s]|$)/i.test(request.tool_name || '')
      const command = request.tool_input?.command ?? request.tool_input?.fullCommandText
      if (isShellTool && typeof command === 'string') {
        return (
          <>
            <div style={{ fontWeight: 500, fontSize: 13 }}>{request.tool_name}</div>
            <pre className="aui-permission-pre">{command}</pre>
          </>
        )
      }
      return <pre className="aui-permission-pre">{JSON.stringify(request, null, 2)}</pre>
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
    <div className="aui-permission" role="alertdialog" aria-live="assertive">
      <div className="aui-permission-header">
        <span className="aui-permission-title">{describeKind(request.kind)}</span>
        {queuedCount > 0 && <span className="aui-permission-queue">+{queuedCount} more waiting</span>}
      </div>
      {request.intention && <div className="aui-permission-intention">{request.intention}</div>}
      <div className="aui-permission-questions">
        {questions.map((item) => {
          const key = item.question
          const selected = selections[key] || []
          const custom = customAnswers[key] || ''
          const customSelected = custom.trim().length > 0
          return (
            <div key={key} className="aui-permission-question">
              {item.header && <div className="aui-permission-question-header">{item.header}</div>}
              <div className="aui-permission-question-text">{item.question}</div>
              <div className="aui-permission-options">
                {(item.options || []).map((option) => {
                  const isSelected = selected.includes(option.label)
                  return (
                    <button
                      key={option.label}
                      type="button"
                      className={`aui-permission-option${isSelected ? ' aui-permission-option-selected' : ''}`}
                      onClick={() => toggleOption(key, option.label, Boolean(item.multiSelect))}
                    >
                      <div className="aui-permission-option-label">{option.label}</div>
                      {option.description && (
                        <div className="aui-permission-option-description">{option.description}</div>
                      )}
                    </button>
                  )
                })}
                <label
                  className={`aui-permission-option aui-permission-option-custom${
                    customSelected ? ' aui-permission-option-selected' : ''
                  }`}
                >
                  <div className="aui-permission-option-label">Other</div>
                  <div className="aui-permission-option-description">
                    Type an answer that is not listed above
                  </div>
                  <input
                    type="text"
                    className="aui-permission-option-input"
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
      <div className="aui-permission-actions">
        <button
          type="button"
          className="aui-permission-btn aui-permission-btn-deny"
          onClick={() => onRespond(request.request_id, 'deny')}
        >
          Cancel
        </button>
        <button
          type="button"
          className="aui-permission-btn aui-permission-btn-approve"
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
    <div className="aui-permission" role="alertdialog" aria-live="assertive">
      <div className="aui-permission-header">
        <span className="aui-permission-title">{describeKind(request.kind)}</span>
        {queuedCount > 0 && <span className="aui-permission-queue">+{queuedCount} more waiting</span>}
      </div>
      {request.intention && <div className="aui-permission-intention">{request.intention}</div>}
      <PermissionDetails request={request} />
      <div className="aui-permission-actions">
        <button
          type="button"
          className="aui-permission-btn aui-permission-btn-deny"
          onClick={() => onRespond(request.request_id, 'deny')}
        >
          Deny
        </button>
        <button
          type="button"
          className="aui-permission-btn aui-permission-btn-all"
          onClick={() => onRespond(request.request_id, 'approve_all')}
        >
          Allow All (this session)
        </button>
        <button
          type="button"
          className="aui-permission-btn aui-permission-btn-approve"
          onClick={() => onRespond(request.request_id, 'approve_once')}
        >
          Approve Once
        </button>
      </div>
    </div>
  )
}
