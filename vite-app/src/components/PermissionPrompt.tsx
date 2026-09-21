import type { PermissionRequestPayload } from './chatTypes'

type PermissionAction = 'approve_once' | 'approve_all' | 'deny'

type PermissionPromptProps = {
  request: PermissionRequestPayload
  queuedCount: number
  onRespond: (requestId: string, action: PermissionAction, feedback?: string) => void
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
    default:
      return 'Perform an action'
  }
}

// Renders the specific details of a permission request (command text, file
// diff, path, url, etc.) based on its `kind`.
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

export function PermissionPrompt({ request, queuedCount, onRespond }: PermissionPromptProps) {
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
