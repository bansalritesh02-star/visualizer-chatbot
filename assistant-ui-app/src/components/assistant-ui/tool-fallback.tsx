import type { ToolCallMessagePartComponent } from '@assistant-ui/react'
import { CheckIcon, ChevronDownIcon, LoaderIcon, XCircleIcon } from 'lucide-react'
import { memo, useEffect, useState } from 'react'
import { useToolTreeControl } from './tool-tree-control'

function formatValue(value: unknown): string {
  if (typeof value === 'string') return value
  try {
    return JSON.stringify(value, null, 2) ?? String(value)
  } catch {
    return String(value)
  }
}

function readArtifact(artifact: unknown): { progress?: string; progressStatus?: string } {
  if (!artifact || typeof artifact !== 'object') return {}
  const record = artifact as Record<string, unknown>
  return {
    progress: typeof record.progress === 'string' ? record.progress : undefined,
    progressStatus: typeof record.progressStatus === 'string' ? record.progressStatus : undefined,
  }
}

const ToolFallbackImpl: ToolCallMessagePartComponent = ({
  toolName,
  argsText,
  result,
  status,
  artifact,
  isError,
}) => {
  const meta = readArtifact(artifact)
  const progressStatus = meta.progressStatus
  const statusType =
    status?.type ??
    (progressStatus === 'running'
      ? 'running'
      : isError || progressStatus === 'error' || progressStatus === 'failed'
        ? 'incomplete'
        : 'complete')
  const isRunning = statusType === 'running' || progressStatus === 'running'
  const isFailed =
    statusType === 'incomplete' || isError || progressStatus === 'error' || progressStatus === 'failed'
  const treeControl = useToolTreeControl()
  const treeMode = treeControl?.mode ?? 'auto'
  const treeModeNonce = treeControl?.nonce ?? 0
  const [open, setOpen] = useState(() =>
    treeMode === 'collapsed' ? false : treeMode === 'expanded' ? true : isRunning || isFailed,
  )

  useEffect(() => {
    if (treeMode === 'collapsed') setOpen(false)
    else if (treeMode === 'expanded') setOpen(true)
  }, [treeMode, treeModeNonce])

  const Icon = isRunning ? LoaderIcon : isFailed ? XCircleIcon : CheckIcon

  return (
    <div className="aui-tool-card">
      <button type="button" className="aui-tool-trigger" onClick={() => setOpen((value) => !value)}>
        <Icon size={16} className={isRunning ? 'aui-spin' : undefined} />
        <span className="aui-tool-trigger-label">
          {isRunning ? 'Running' : isFailed ? 'Failed' : 'Used'} tool: <b>{toolName}</b>
        </span>
        {meta.progress && <span className="aui-tool-progress">{meta.progress}</span>}
        <ChevronDownIcon size={16} style={{ transform: open ? 'rotate(180deg)' : undefined }} />
      </button>
      {open && (
        <div className="aui-tool-body">
          {argsText && <pre className="aui-tool-pre">{argsText}</pre>}
          {result !== undefined && (
            <div>
              <div style={{ marginBottom: 4, fontWeight: 500, opacity: 0.7 }}>Result</div>
              <pre className="aui-tool-pre">{formatValue(result)}</pre>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export const ToolFallback = memo(ToolFallbackImpl) as ToolCallMessagePartComponent
