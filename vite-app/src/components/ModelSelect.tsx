import {useEffect, useRef, useState} from 'react'
import type { ModelEntry } from '../hooks/useModels'

type ModelSelectProps = {
  models: readonly ModelEntry[]
  selectedModel: string
  onSelectModel: (modelId: string) => void
  disabled?: boolean
}

export function ModelSelect({ models, selectedModel, onSelectModel, disabled = false }: ModelSelectProps) {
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

    const handleSelect = (id: string) => {
        onSelectModel(id)
        setIsOpen(false)
    }

    // Show the name of the currently selected model (fall back to id if not found).
    const displayName = models.find((m) => m.id === selectedModel)?.name ?? selectedModel

    return (
        <div ref={containerRef} className="model-selection">
            <button
                type="button"
                className="model-selection-trigger"
                onClick={() => setIsOpen((prev) => !prev)}
                disabled={disabled}
            >
                {displayName}
            </button>
            {isOpen ? (
                <div className="model-selection-popup">
                    {models.map((model) => (
                        <button key={model.id} type="button" className="model-selection-option" onClick={() => handleSelect(model.id)}>
                            {model.name}
                        </button>
                    ))}
                </div>
            ) : null}
        </div>
    )
}