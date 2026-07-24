import { useEffect, useRef, useState } from 'react'

export const modelOptions = ['github copilot', 'DVT LLMs'] as const
export type ModelOption = (typeof modelOptions)[number]

type ModelSelectionProps = {
  selectedModel: ModelOption
  onSelectModel: (model: ModelOption) => void
  disabled?: boolean
}

export function ModelSelection({ selectedModel, onSelectModel, disabled = false }: ModelSelectionProps) {
  const [isOpen, setIsOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handleOutsideClick = (event: MouseEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }

    document.addEventListener('mousedown', handleOutsideClick)
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick)
    }
  }, [])

  useEffect(() => {
    if (disabled) {
      setIsOpen(false)
    }
  }, [disabled])

  const handleSelect = (model: ModelOption) => {
    onSelectModel(model)
    setIsOpen(false)
  }

  return (
    <div ref={containerRef} className="model-selection">
      <button
        type="button"
        className="model-selection-trigger"
        onClick={() => setIsOpen((prev) => !prev)}
        disabled={disabled}
      >
        {selectedModel}
      </button>
      {isOpen ? (
        <div className="model-selection-popup">
          {modelOptions.map((model) => (
            <button key={model} type="button" className="model-selection-option" onClick={() => handleSelect(model)}>
              {model}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  )
}
