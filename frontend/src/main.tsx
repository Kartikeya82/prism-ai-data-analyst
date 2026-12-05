import '@fontsource-variable/inter-tight'
import '@fontsource-variable/jetbrains-mono'
import '@fontsource-variable/newsreader'
import { StrictMode } from 'react'
import { flushSync } from 'react-dom'
import { createRoot } from 'react-dom/client'
import App from './App.tsx'
import './index.css'
import Landing from './Landing.tsx'

const root = createRoot(document.getElementById('root')!)

// Rendered at once, so the page is there when the page transition takes its picture.
flushSync(() => root.render(<StrictMode>{location.pathname.startsWith('/app') ? <App /> : <Landing />}</StrictMode>))
