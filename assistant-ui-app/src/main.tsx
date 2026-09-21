import './polyfills/chrome87'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './chat-layout.css'
import App from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
