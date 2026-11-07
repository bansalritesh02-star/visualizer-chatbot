import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { ChatHeader } from '@/components/ChatHeader'
import { PermissionPrompt } from '@/components/PermissionPrompt'
import { Thread } from '@/components/assistant-ui/thread'
import { useHealthCheck } from '@/hooks/useHealthCheck'
import { useVisualizerChatStore, VisualizerChatProvider } from '@/runtime/VisualizerChatProvider'

type ThemeMode = 'light' | 'dark'

type VisualizerTheme = {
  mode: ThemeMode
  colors: Record<string, string>
}

type RgbColor = {
  red: number
  green: number
  blue: number
  alpha: number
}

const VISUALIZER_THEME_STORAGE_KEY = 'visualizerTheme'

function parseVisualizerTheme(serializedTheme: string | null): VisualizerTheme | undefined {
  if (!serializedTheme) return undefined
  try {
    const theme = JSON.parse(serializedTheme) as Partial<VisualizerTheme>
    if ((theme.mode === 'light' || theme.mode === 'dark') && theme.colors && typeof theme.colors === 'object') {
      return { mode: theme.mode, colors: theme.colors }
    }
  } catch {
    // Fall through
  }
  return undefined
}

function readVisualizerTheme(): VisualizerTheme {
  const storedTheme = parseVisualizerTheme(sessionStorage.getItem(VISUALIZER_THEME_STORAGE_KEY))
  if (storedTheme) return storedTheme
  const serializedTheme = new URLSearchParams(window.location.search).get('visualizerTheme')
  return parseVisualizerTheme(serializedTheme) ?? { mode: 'light', colors: {} }
}

function parseColor(value: string | undefined): RgbColor | undefined {
  const match = value?.match(/^rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)$/)
  if (!match) return undefined
  return {
    red: Number(match[1]),
    green: Number(match[2]),
    blue: Number(match[3]),
    alpha: match[4] === undefined ? 1 : Number(match[4]),
  }
}

function compositeColor(color: RgbColor, background: RgbColor): RgbColor {
  return {
    red: color.red * color.alpha + background.red * (1 - color.alpha),
    green: color.green * color.alpha + background.green * (1 - color.alpha),
    blue: color.blue * color.alpha + background.blue * (1 - color.alpha),
    alpha: 1,
  }
}

function relativeLuminance(color: RgbColor): number {
  const channel = (value: number) => {
    const normalized = value / 255
    return normalized <= 0.03928 ? normalized / 12.92 : ((normalized + 0.055) / 1.055) ** 2.4
  }
  return 0.2126 * channel(color.red) + 0.7152 * channel(color.green) + 0.0722 * channel(color.blue)
}

function contrastRatio(foreground: RgbColor, background: RgbColor): number {
  const foregroundLuminance = relativeLuminance(foreground)
  const backgroundLuminance = relativeLuminance(background)
  return (
    (Math.max(foregroundLuminance, backgroundLuminance) + 0.05) /
    (Math.min(foregroundLuminance, backgroundLuminance) + 0.05)
  )
}

function readableColor(foreground: string | undefined, background: string | undefined, fallback: string): string {
  const parsedForeground = parseColor(foreground)
  const parsedBackground = parseColor(background)
  if (!parsedForeground || !parsedBackground) {
    return foreground ?? fallback
  }

  const opaqueBackground =
    parsedBackground.alpha === 1
      ? parsedBackground
      : compositeColor(parsedBackground, { red: 0, green: 0, blue: 0, alpha: 1 })
  const opaqueForeground =
    parsedForeground.alpha === 1 ? parsedForeground : compositeColor(parsedForeground, opaqueBackground)
  if (contrastRatio(opaqueForeground, opaqueBackground) >= 4.5) {
    return foreground ?? fallback
  }

  const white = { red: 255, green: 255, blue: 255, alpha: 1 }
  const black = { red: 0, green: 0, blue: 0, alpha: 1 }
  return contrastRatio(white, opaqueBackground) >= contrastRatio(black, opaqueBackground) ? '#fff' : '#000'
}

function createPaletteStyle(colors: Record<string, string>): CSSProperties {
  const color = (name: string) => colors[name]
  const textOnBase = readableColor(color('text'), color('base'), '#000')
  const textOnButton = readableColor(color('buttonText'), color('button'), '#fff')
  const textOnHighlight = readableColor(color('highlightedText'), color('highlight'), '#fff')
  const textOnDark = readableColor(color('brightText'), color('dark'), '#fff')
  const textOnAlternateBase = readableColor(color('text'), color('alternateBase'), '#000')
  return {
    '--accent': color('highlight') || '#2563eb',
    '--accent-hover': color('link') || '#1d4ed8',
    '--bg-app': color('window') || '#f8fafc',
    '--bg-code-block': color('dark') || '#1e293b',
    '--bg-code-inline': color('alternateBase') || '#e2e8f0',
    '--bg-header': color('button') || '#1e293b',
    '--bg-input': color('base') || '#ffffff',
    '--bg-message-bot': color('base') || '#ffffff',
    '--bg-message-user': color('highlight') || '#2563eb',
    '--bg-mic-btn': color('button') || '#334155',
    '--bg-tool-call': color('alternateBase') || '#f1f5f9',
    '--border': color('mid') || '#cbd5e1',
    '--border-tool-call': color('highlight') || '#93c5fd',
    '--color-code-block': textOnDark,
    '--color-header-text': textOnButton,
    '--color-header-border': color('mid') || '#475569',
    '--color-header-hover': color('alternateBase') || '#334155',
    '--color-link': color('link') || '#2563eb',
    '--color-inline-code': textOnAlternateBase,
    '--color-message-user': textOnHighlight,
    '--color-text': textOnBase,
    '--color-text-bot': textOnBase,
    '--color-text-muted': color('placeholderText') || '#64748b',
    '--color-text-reasoning': textOnBase,
    '--color-text-tool-call': textOnAlternateBase,
  } as CSSProperties
}

function useQtCopyFix() {
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'c' && (e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey) {
        const selection = window.getSelection()
        if (selection && selection.toString().length > 0) {
          document.execCommand('copy')
          e.stopPropagation()
        }
      }
    }
    document.addEventListener('keydown', handleKeyDown, true)
    return () => document.removeEventListener('keydown', handleKeyDown, true)
  }, [])
}

function ChatShell() {
  useQtCopyFix()
  const initialTheme = readVisualizerTheme()
  const [theme, setTheme] = useState<ThemeMode>(initialTheme.mode)
  const [themeColors, setThemeColors] = useState<Record<string, string>>(initialTheme.colors)
  const healthStatus = useHealthCheck()
  const {
    selectedAgent,
    setSelectedAgent,
    codingAgent,
    clearChat,
    isRunning,
    permissionQueue,
    respondToPermission,
    sendText,
  } = useVisualizerChatStore()

  useEffect(() => {
    const handleVisualizerThemeChange = (event: Event) => {
      const themeChange = event as CustomEvent<VisualizerTheme>
      if (
        (themeChange.detail?.mode === 'dark' || themeChange.detail?.mode === 'light') &&
        themeChange.detail.colors
      ) {
        setTheme(themeChange.detail.mode)
        setThemeColors(themeChange.detail.colors)
        sessionStorage.setItem(VISUALIZER_THEME_STORAGE_KEY, JSON.stringify(themeChange.detail))
      }
    }

    window.addEventListener('visualizer-theme-change', handleVisualizerThemeChange)
    return () => window.removeEventListener('visualizer-theme-change', handleVisualizerThemeChange)
  }, [])

  const sendTextRef = useRef(sendText)
  sendTextRef.current = sendText

  useEffect(() => {
    const handleWriteQuery = (event: Event) => {
      const query = (event as CustomEvent<string>).detail
      if (typeof query !== 'string' || !query.trim()) return
      void sendTextRef.current(query)
    }
    window.addEventListener('Write_Query', handleWriteQuery)
    return () => window.removeEventListener('Write_Query', handleWriteQuery)
  }, [])

  useEffect(() => {
    const handleVisualizerSendMessage = (event: Event) => {
      const text = (event as CustomEvent<{ text?: string }>).detail?.text?.trim()
      if (!text) return
      void sendTextRef.current(text)
    }
    window.addEventListener('visualizer-send-message', handleVisualizerSendMessage)
    return () => window.removeEventListener('visualizer-send-message', handleVisualizerSendMessage)
  }, [])

  return (
    <div className="aui-shell" data-theme={theme} style={createPaletteStyle(themeColors)}>
      <ChatHeader
        selectedAgent={selectedAgent}
        onSelectAgent={setSelectedAgent}
        onClearChat={clearChat}
        isWaiting={isRunning}
        healthStatus={healthStatus}
        codingAgent={codingAgent}
      />
      <div className="aui-main">
        <Thread />
      </div>
      {permissionQueue[0] && (
        <PermissionPrompt
          request={permissionQueue[0]}
          queuedCount={permissionQueue.length - 1}
          onRespond={respondToPermission}
        />
      )}
    </div>
  )
}

export default function App() {
  return (
    <VisualizerChatProvider>
      <ChatShell />
    </VisualizerChatProvider>
  )
}
