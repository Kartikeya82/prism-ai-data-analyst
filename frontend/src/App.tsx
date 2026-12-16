import { useCallback, useEffect, useState } from 'react'
import { Logo } from './components/Logo'
import { ModelMenu } from './components/ModelMenu'
import { Opening } from './components/Opening'
import { Panels } from './components/Panels'
import { RunsMenu } from './components/RunsMenu'
import { ThemeSwitch } from './components/ThemeSwitch'
import { openStudio } from './studio/openStudio'
import { useTheme } from './theme'

export default function App() {
  const { dark, toggle } = useTheme()
  // index.html sets data-opening when the visitor has just come from the landing page.
  const [opening, setOpening] = useState(() => document.documentElement.hasAttribute('data-opening'))
  const [arrived, setArrived] = useState(false)
  const [datasetId, setDatasetId] = useState<string | null>(null) // the file the open chat is about
  const [wanted, setWanted] = useState<{ answer: string } | null>(null) // picked in the Runs panel
  const finish = useCallback(() => {
    delete document.documentElement.dataset.opening
    setOpening(false)
    setArrived(true)
  }, [])

  // A page brought back by the Back button would still hold the last file; start empty instead.
  useEffect(() => {
    const onShow = (event: PageTransitionEvent) => event.persisted && location.reload()
    addEventListener('pageshow', onShow)
    return () => removeEventListener('pageshow', onShow)
  }, [])

  return (
    <div className="flex min-h-dvh flex-col gap-3 p-3 lg:h-dvh" data-seen={arrived || undefined}>
      <title>Prism workspace</title>
      {opening && <Opening onDone={finish} />}
      <header inert={opening} className="flex items-center gap-3 px-3 py-1">
        <h1>
          <Logo />
        </h1>
        <p className="hidden text-sm text-muted sm:block">Ask your data, check every answer.</p>
        <div className="ml-auto flex items-center gap-3">
          <button type="button" disabled={!datasetId} title={datasetId ? 'Open this file in Prism Studio, to build a dashboard' : 'Open a file first'} onClick={() => datasetId && openStudio(datasetId)} className="cursor-pointer rounded-full border border-line bg-card px-3 py-1.5 text-sm hover:border-accent disabled:cursor-not-allowed disabled:opacity-50">Advanced analytics</button>
          <RunsMenu onOpen={(answer) => setWanted({ answer })} />
          <ModelMenu />
          <ThemeSwitch dark={dark} onToggle={toggle} />
        </div>
      </header>
      <main inert={opening} className="flex flex-1 flex-col lg:min-h-0">
        <Panels live wanted={wanted} onDataset={setDatasetId} />
      </main>
    </div>
  )
}
