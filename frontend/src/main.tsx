import '@fontsource-variable/inter-tight'
import '@fontsource-variable/jetbrains-mono'
import '@fontsource-variable/newsreader'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.tsx'
import './index.css'
import Landing from './Landing.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>{location.pathname.startsWith('/app') ? <App /> : <Landing />}</StrictMode>,
)
