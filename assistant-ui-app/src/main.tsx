import './polyfills/chrome87'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './chat-layout.css'
import App from './App.tsx'

// Qt WebEngine debug builds can FATAL on layout re-entrancy from CSS transform
// animations / smooth scroll during lifecycle updates. Mark the document so we
// can disable those effects while keeping them in normal browsers.
const ua = navigator.userAgent || ''
if (/QtWebEngine|Qt\//i.test(ua) || /Chrome\/8[0-9]\./.test(ua)) {
  document.documentElement.setAttribute('data-qt-webengine', '1')
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
