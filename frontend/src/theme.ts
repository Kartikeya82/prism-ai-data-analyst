import { useLayoutEffect, useState } from 'react'
import { flushSync } from 'react-dom'

type Theme = 'light' | 'dark'

function initialTheme(): Theme {
  const saved = localStorage.getItem('theme')
  if (saved === 'light' || saved === 'dark') return saved
  return 'dark'
}

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(initialTheme)

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])

  function toggle(button: HTMLButtonElement) {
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

  return { dark: theme === 'dark', toggle }
}
