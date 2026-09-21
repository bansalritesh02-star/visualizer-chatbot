import type { PermissionAction, PermissionRequestPayload } from '../runtime/types'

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

export function PermissionPrompt({ request, queuedCount, onRespond }: PermissionPromptProps) {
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
