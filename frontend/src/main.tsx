import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './theme.css'
import App from './App.tsx'
import { applyTheme, readTheme } from './theme'
import { installPinFetch } from './panelLock'

applyTheme(readTheme())
// Asks for the PIN whenever the backend says an action needs it, then retries.
installPinFetch()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
