import { useEffect, useState } from 'react'
import { ChatPanel } from './components/ChatPanel'
import { Workspace } from './components/Workspace'

type Theme = 'light' | 'dark'

function initialTheme(): Theme {
  const saved = localStorage.getItem('theme')
  if (saved === 'light' || saved === 'dark') return saved
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export default function App() {
  const [theme, setTheme] = useState<Theme>(initialTheme)
  const other: Theme = theme === 'light' ? 'dark' : 'light'

  useEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])

  function switchTheme() {
    setTheme(other)
    localStorage.setItem('theme', other)
  }

  return (
    <div className="flex min-h-dvh flex-col lg:h-dvh">
      <header className="flex h-14 shrink-0 items-center gap-4 bg-head px-4 text-on-head sm:px-6">
        <h1 className="flex items-center gap-2.5 text-lg font-bold tracking-tight">
          <svg viewBox="0 0 24 24" className="size-6" fill="none" stroke="currentColor" aria-hidden>
            <path d="M12 3 22 20H2Z" strokeWidth="1.8" strokeLinejoin="round" />
            <path d="M2 14l7.500-1.500M14.500 12.500 22 11M15 15l7 1" strokeWidth="1.2" />
          </svg>
          Prism
        </h1>
        <p className="ml-auto text-sm sm:ml-4">No dataset loaded</p>
        <button
          type="button"
          onClick={switchTheme}
          className="btn border border-on-head/40 hover:bg-on-head/10 sm:ml-auto"
        >
          {other === 'dark' ? 'Dark' : 'Light'} theme
        </button>
      </header>
      <div className="grid flex-1 lg:min-h-0 lg:grid-cols-[25rem_minmax(0,1fr)]">
        <ChatPanel />
        <Workspace />
      </div>
    </div>
  )
}
