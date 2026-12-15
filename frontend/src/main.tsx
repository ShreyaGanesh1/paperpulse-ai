import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import RagAssistant from './RagAssistant.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
    <RagAssistant />
  </StrictMode>,
)
