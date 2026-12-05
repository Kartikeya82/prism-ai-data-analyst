import { useEffect, useState } from 'react'
import { ChatPanel } from './components/ChatPanel'
import { DataRail } from './components/DataRail'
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
    <div className="flex min-h-dvh flex-col gap-3 p-3 lg:h-dvh">
      <header className="flex items-center gap-3 px-3 py-1">
        <h1 className="flex items-center gap-2.5 text-2xl font-bold tracking-tight">
          <svg viewBox="0 0 32 32" className="size-8" aria-hidden>
            <path d="M16 3 30 28H16Z" fill="#1f5ae8" />
            <path d="M16 3 2 28h14Z" fill="#12a8f5" />
          </svg>
          prism
        </h1>
        <p className="hidden text-sm text-muted sm:block">Ask your data, check every answer.</p>
        <button
          type="button"
          onClick={switchTheme}
          className="ml-auto cursor-pointer rounded-full border border-line bg-card px-5 py-2 text-sm font-semibold hover:border-accent"
        >
          {other === 'dark' ? 'Dark' : 'Light'} theme
        </button>
      </header>
      <div className="frame flex flex-1 flex-col gap-3 p-3 lg:grid lg:min-h-0 lg:grid-cols-[15rem_minmax(0,1fr)_22rem]">
        <Workspace />
        <ChatPanel />
        <DataRail />
      </div>
    </div>
  )
}
