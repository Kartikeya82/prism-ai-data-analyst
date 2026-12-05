import { Logo } from './components/Logo'
import { Panels } from './components/Panels'
import { ThemeSwitch } from './components/ThemeSwitch'
import { useTheme } from './theme'

export default function App() {
  const { dark, toggle } = useTheme()

  return (
    <div className="flex min-h-dvh flex-col gap-3 p-3 lg:h-dvh">
      <title>Prism workspace</title>
      <header className="flex items-center gap-3 px-3 py-1">
        <h1>
          <Logo />
        </h1>
        <p className="hidden text-sm text-muted sm:block">Ask your data, check every answer.</p>
        <div className="ml-auto">
          <ThemeSwitch dark={dark} onToggle={toggle} />
        </div>
      </header>
      <main className="flex flex-1 flex-col lg:min-h-0">
        <Panels />
      </main>
    </div>
  )
}
