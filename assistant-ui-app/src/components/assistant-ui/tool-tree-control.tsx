import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'

export type ToolTreeMode = 'auto' | 'collapsed' | 'expanded'

type ToolTreeControlValue = {
  mode: ToolTreeMode
  nonce: number
  setAll: (mode: Exclude<ToolTreeMode, 'auto'>) => void
}

const ToolTreeControlContext = createContext<ToolTreeControlValue | null>(null)

export function ToolTreeControlProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<ToolTreeMode>('auto')
  const [nonce, setNonce] = useState(0)
  const setAll = useCallback((next: Exclude<ToolTreeMode, 'auto'>) => {
    setMode(next)
    setNonce((current) => current + 1)
  }, [])
  const value = useMemo(() => ({ mode, nonce, setAll }), [mode, nonce, setAll])
  return <ToolTreeControlContext.Provider value={value}>{children}</ToolTreeControlContext.Provider>
}

export function useToolTreeControl(): ToolTreeControlValue | null {
  return useContext(ToolTreeControlContext)
}
