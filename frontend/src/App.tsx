import { useLayoutEffect, useState } from 'react'
import { flushSync } from 'react-dom'
import { ChatPanel } from './components/ChatPanel'
import { DataRail } from './components/DataRail'
import { ThemeSwitch } from './components/ThemeSwitch'
import { Workspace } from './components/Workspace'

type Theme = 'light' | 'dark'

function initialTheme(): Theme {
  const saved = localStorage.getItem('theme')
  if (saved === 'light' || saved === 'dark') return saved
  return 'dark'
}

export default function App() {
  const [theme, setTheme] = useState<Theme>(initialTheme)

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])

  function toggleTheme(button: HTMLButtonElement) {
    const next: Theme = theme === 'light' ? 'dark' : 'light'
    const apply = () => {
      flushSync(() => setTheme(next))
      localStorage.setItem('theme', next)
    }
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (still || !document.startViewTransition) return apply()
    const box = button.getBoundingClientRect()
    const root = document.documentElement.style
    root.setProperty('--switch-x', `${box.left + box.width / 2}px`)
    root.setProperty('--switch-y', `${box.top + box.height / 2}px`)
    document.startViewTransition(apply)
  }

  return (
    <div className="flex min-h-dvh flex-col gap-3 p-3 lg:h-dvh">
      <header className="flex items-center gap-3 px-3 py-1">
        <h1 className="flex items-center gap-2.5 text-2xl font-bold tracking-tight">
          <svg viewBox="0 0 32 32" className="size-8" aria-hidden>
            <path d="M16 3 30 28H16Z" fill="var(--series-2)" />
            <path d="M16 3 2 28h14Z" fill="var(--series-3)" />
          </svg>
          prism
        </h1>
        <p className="hidden text-sm text-muted sm:block">Ask your data, check every answer.</p>
        <div className="ml-auto">
          <ThemeSwitch dark={theme === 'dark'} onToggle={toggleTheme} />
        </div>
      </header>
      <div className="flex flex-1 flex-col gap-3 rounded-2xl border border-line bg-frame p-3 lg:grid lg:min-h-0 lg:grid-cols-[15rem_minmax(0,1fr)_22rem]">
        <Workspace />
        <ChatPanel />
        <DataRail />
      </div>
    </div>
  )
}
