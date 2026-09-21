import '@assistant-ui/react-markdown/styles/dot.css'
import {
  MarkdownTextPrimitive,
  unstable_memoizeMarkdownComponents as memoizeMarkdownComponents,
  useIsMarkdownCodeBlock,
  type CodeHeaderProps,
} from '@assistant-ui/react-markdown'
import { CheckIcon, CopyIcon } from 'lucide-react'
import { memo, useState, type FC } from 'react'
import remarkGfm from 'remark-gfm'

const MarkdownTextImpl = () => {
  return (
    <MarkdownTextPrimitive
      remarkPlugins={[remarkGfm]}
      className="aui-md"
      components={defaultComponents}
      defer
    />
  )
}

export const MarkdownText = memo(MarkdownTextImpl)

const CodeHeader: FC<CodeHeaderProps> = ({ language, code }) => {
  const [isCopied, setIsCopied] = useState(false)
  const onCopy = () => {
    if (!code || isCopied) return
    void navigator.clipboard?.writeText(code).then(() => {
      setIsCopied(true)
      setTimeout(() => setIsCopied(false), 2000)
    })
  }

  return (
    <div
      style={{
        marginTop: 12,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        borderRadius: '8px 8px 0 0',
        border: '1px solid var(--border)',
        borderBottom: 0,
        background: 'var(--bg-code-block)',
        color: 'var(--color-code-block)',
        padding: '6px 12px',
        fontSize: 12,
      }}
    >
      <span style={{ fontWeight: 500, textTransform: 'lowercase', opacity: 0.8 }}>{language}</span>
      <button
        type="button"
        className="aui-icon-btn"
        onClick={onCopy}
        title="Copy"
        style={{ color: 'var(--color-code-block)' }}
      >
        {isCopied ? <CheckIcon size={14} /> : <CopyIcon size={14} />}
      </button>
    </div>
  )
}

const defaultComponents = memoizeMarkdownComponents({
  h1: ({ children }) => <h1 style={{ margin: '1em 0 0.4em', fontSize: '1.25rem' }}>{children}</h1>,
  h2: ({ children }) => <h2 style={{ margin: '1em 0 0.4em', fontSize: '1.1rem' }}>{children}</h2>,
  h3: ({ children }) => <h3 style={{ margin: '0.9em 0 0.35em', fontSize: '1rem' }}>{children}</h3>,
  p: ({ children }) => <p>{children}</p>,
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noreferrer">
      {children}
    </a>
  ),
  ul: ({ children }) => <ul>{children}</ul>,
  ol: ({ children }) => <ol>{children}</ol>,
  pre: ({ children }) => <pre>{children}</pre>,
  code: function Code({ className, children, ...props }) {
    const isCodeBlock = useIsMarkdownCodeBlock()
    if (isCodeBlock) {
      return (
        <code className={className} {...props}>
          {children}
        </code>
      )
    }
    return (
      <code className={className} {...props}>
        {children}
      </code>
    )
  },
  CodeHeader,
})
