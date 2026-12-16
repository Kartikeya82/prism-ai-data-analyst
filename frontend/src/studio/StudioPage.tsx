import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { postJson, request } from '../api'
import AskPanel from './AskPanel'
import Canvas from './Canvas'
import ExportDialog from './ExportDialog'
import ChipRow from './ChipRow'
import FilterBar from './FilterBar'
import GrainSwitch from './GrainSwitch'
import { type Action, apply } from './interactions'
import { EngineNotice, LockNotice, NewerNotice, RemapPanel } from './Notices'
import { createRunQueue } from './runQueue'
import { decodeState, encodeState } from './statelink'
import type { Choices, Dashboard, Place, Proposal, Run, StudioState } from './types'

// Prism Studio. Week 4: runs wait 300 ms and replace each other, undo and redo, one editing window
// at a time, a notice when the data has a newer version, and field mapping when it changed.

const BASE = '/api/studio'
const WINDOW = (() => {  // names this browser window for the edit lock
  const kept = sessionStorage.getItem('studio-window')
  if (kept) return kept
  const made = crypto.randomUUID()
  sessionStorage.setItem('studio-window', made)
  return made
})()
const asWindow = { 'X-Studio-Window': WINDOW }
const EMPTY: StudioState = { filters: {}, selections: {} }

// The view lives in the address bar (#s=...), so a reload or a copied link opens the same view.
const fromAddress = () => decodeState(new URLSearchParams(location.hash.slice(1)).get('s') ?? '') ?? EMPTY

export default function StudioPage() {
  const [datasetId, setDatasetId] = useState(() => new URLSearchParams(location.search).get('dataset') ?? '')
  const [datasets, setDatasets] = useState<{ dataset_id: string; name: string }[]>([])
  const [dashboard, setDashboard] = useState<Dashboard | null>(null)
  const [state, setState] = useState<StudioState>(fromAddress)
  const [run, setRun] = useState<Run | null>(null)
  const [choices, setChoices] = useState<Record<string, Choices>>({})
  const [error, setError] = useState('')
  const [fresh, setFresh] = useState<Set<string>>(new Set())  // tiles the newest run has finished
  const [waiting, setWaiting] = useState(true)  // the state changed and its run has not finished
  const [newer, setNewer] = useState<'' | 'version' | 'deleted'>('')
  const [readOnly, setReadOnly] = useState(false)
  const [exporting, setExporting] = useState(false)
  const [engine, setEngine] = useState<'auto' | 'spark' | 'duckdb'>('auto')  // asked for, in this view only
  const [switchedFrom, setSwitchedFrom] = useState('')  // the engine a switch to DuckDB left
  const [again, setAgain] = useState(0)  // Retry runs the same state again

  useEffect(() => {
    if (datasetId) return
    request('/datasets').then((body) => setDatasets(body.datasets)).catch((e: Error) => setError(e.message))
  }, [datasetId])

  useEffect(() => {
    if (!datasetId) return
    let live = true
    // ?dashboard=<id> opens a saved dashboard; otherwise a starter one is made for the dataset.
    const saved = new URLSearchParams(location.search).get('dashboard')
    ;(saved ? request(`${BASE}/dashboards/${saved}`) : postJson(`${BASE}/dashboards`, { dataset_id: datasetId }))
      .then(async (body: Dashboard) => {
        if (!live) return
        setDashboard(body)
        const entries = await Promise.all(body.spec.filters.map(async (f) => [f.id, (await request(`${BASE}/dashboards/${body.id}/filters/${f.id}/options`)) as Choices] as const))
        if (live) setChoices(Object.fromEntries(entries))
      })
      .catch((e: Error) => live && setError(e.message))
    return () => { live = false }
  }, [datasetId])

  useEffect(() => {
    const text = encodeState(state)
    history.replaceState(null, '', `${location.pathname}${location.search}${text === encodeState(EMPTY) ? '' : `#s=${text}`}`)
  }, [state])

  const id = dashboard?.id
  const broken = dashboard?.compatibility.state === 'Broken'
  const version = dashboard?.dataset_version
  const queue = useRef<ReturnType<typeof createRunQueue>>(undefined)
  useEffect(() => {
    if (!id || broken) return
    const q = createRunQueue(
      {
        start: (st) => postJson(`${BASE}/dashboards/${id}/run`, { state: st, engine, ...(switchedFrom ? { switched_from: switchedFrom } : {}) }),
        get: (run) => request(`${BASE}/runs/${run}`),
        cancel: (run) => request(`${BASE}/runs/${run}`, { method: 'DELETE' }),
      },
      {
        pending: () => { setWaiting(true); setFresh(new Set()) },
        update: (got) => {
          // Tiles the new run has not reached keep their old numbers, greyed, until it does.
          setRun((before) => ({ ...got, tiles: { ...(before?.tiles ?? {}), ...got.tiles } }))
          setFresh(new Set(Object.keys(got.tiles)))
          if (got.status !== 'running') setWaiting(false)
        },
        fail: (message) => { setError(message); setWaiting(false) },
      },
    )
    queue.current = q
    return () => { q.stop(); queue.current = undefined }
  }, [id, broken, version, engine, switchedFrom])
  useEffect(() => { queue.current?.schedule(state) }, [state, id, broken, version, engine, switchedFrom, again])

  // One window edits at a time: this one asks for the lock when it opens and every ten seconds.
  const hold = useCallback((takeOver = false) => {
    if (!id) return
    postJson(`${BASE}/dashboards/${id}/lock`, { window: WINDOW, take_over: takeOver })
      .then((got) => setReadOnly(!got.held))
      .catch(() => {}) // offline: leave the page as it is
  }, [id])
  useEffect(() => {
    hold()
    const beat = setInterval(() => hold(), 10_000)
    return () => clearInterval(beat)
  }, [hold])

  // The backend says when a dataset gets a new version or is deleted.
  useEffect(() => {
    if (typeof EventSource === 'undefined' || !datasetId) return
    const source = new EventSource(`${BASE}/datasets/events`)
    const heard = (kind: 'version' | 'deleted') => (e: MessageEvent) => {
      if (JSON.parse(e.data).dataset_id === datasetId) setNewer(kind)
    }
    source.addEventListener('new_version', heard('version') as EventListener)
    source.addEventListener('deleted', heard('deleted') as EventListener)
    return () => source.close()
  }, [datasetId])

  const act = (action: Action) => setState((now) => apply(now, action))

  // Changes to the dashboard itself go through here: the answer is the new dashboard, or a sentence.
  const edit = async (path: string, body?: unknown, method = 'POST') => {
    try {
      const got: Dashboard = await request(`${BASE}/dashboards/${id}${path}`, { method, headers: { 'Content-Type': 'application/json', ...asWindow }, body: body === undefined ? undefined : JSON.stringify(body) })
      setDashboard(got)
      setError('')
      return got
    } catch (e) {
      setError((e as Error).message)
      return null
    }
  }

  // A layout change is saved when the drag is released; if it is refused the old layout comes back.
  const saveLayout = async (layout: Place[]) => {
    if (!dashboard) return
    const before = dashboard
    setDashboard({ ...dashboard, spec: { ...dashboard.spec, layout } })
    if (!(await edit('', { ...dashboard.spec, layout }, 'PUT'))) setDashboard(before)
  }

  const refreshChoices = async (body: Dashboard) => {
    const entries = await Promise.all(body.spec.filters.map(async (f) => [f.id, (await request(`${BASE}/dashboards/${body.id}/filters/${f.id}/options`)) as Choices] as const))
    setChoices(Object.fromEntries(entries))
  }
  // A confirmed proposal: its patch is saved (and recorded for undo), its filter values are set.
  const applyProposal = async (p: Proposal) => {
    if (p.patch.length) {
      const got = await edit('/patch', { patch: { ops: p.patch }, summary: p.summary })
      if (!got) return false
      void refreshChoices(got)
    }
    const set = p.state?.filters
    if (set) setState((now) => ({ ...now, filters: { ...now.filters, ...set } }))
    return true
  }
  const useNewer = async () => {
    if (await edit('/remap', { mapping: {} })) { setNewer(''); if (dashboard) void refreshChoices(dashboard) }
  }
  const failedTiles = run && run.status !== 'running' ? Object.values(run.tiles).filter((t) => t.status === 'failed').length : 0
  const onSpark = engine === 'spark' || (engine === 'auto' && (run?.engine ?? dashboard?.engine ?? '').startsWith('spark'))
  const switchToDuckdb = () => { setSwitchedFrom(run?.engine ?? dashboard?.engine ?? ''); setEngine('duckdb'); setError('') }
  const updating = useMemo(() => (tile: string) => waiting && !fresh.has(tile), [waiting, fresh])

  if (!datasetId) {
    return (
      <main style={{ padding: 24 }}>
        <h1>Prism Studio</h1>
        <p>Pick a dataset.</p>
        <select defaultValue="" onChange={(e) => setDatasetId(e.target.value)}>
          <option value="" disabled>Choose…</option>
          {datasets.map((d) => <option key={d.dataset_id} value={d.dataset_id}>{d.name}</option>)}
        </select>
        {error && <p role="alert">{error}</p>}
      </main>
    )
  }

  return (
    <main className="mx-auto grid max-w-6xl gap-3 p-6">
      <h1 className="text-xl font-semibold">Prism Studio</h1>
      {error && !(onSpark && /Spark/.test(error)) && <p role="alert">{error}</p>}
      {onSpark && (failedTiles > 0 || /Spark/.test(error)) && (
        <EngineNotice failed={failedTiles} message={error} onRetry={() => { setError(''); setAgain((n) => n + 1) }} onSwitch={switchToDuckdb} />
      )}
      {run?.note && <p role="status" className="card p-3 text-sm">{run.note}</p>}
      {dashboard && (
        <p className="text-sm text-[var(--muted)]">
          Data version {run?.dataset_version ?? dashboard.dataset_version} · engine {run?.engine ?? dashboard.engine} · {dashboard.compatibility.state}{run?.queries !== undefined && run.status !== 'running' ? ` · ${run.queries} queries` : ''}
        </p>
      )}
      {!dashboard && !error && <OpeningSkeleton />}
      {newer && <NewerNotice deleted={newer === 'deleted'} onUpdate={useNewer} />}
      {readOnly && <LockNotice onTakeOver={() => hold(true)} />}
      {broken && dashboard && <RemapPanel dashboard={dashboard} disabled={readOnly} onApply={(mapping) => void edit('/remap', { mapping })} />}
      {dashboard && (
        <>
          <div className="flex gap-2 text-sm">
            <button type="button" className="card px-3 py-1" disabled={readOnly || !dashboard.can_undo} onClick={() => void edit('/undo')}>Undo</button>
            <button type="button" className="card px-3 py-1" disabled={readOnly || !dashboard.can_redo} onClick={() => void edit('/redo')}>Redo</button>
            <label className="ml-auto flex items-center gap-1">
              Engine
              <select value={engine} onChange={(e) => { setSwitchedFrom(''); setError(''); setEngine(e.target.value as 'auto' | 'spark' | 'duckdb') }}>
                <option value="auto">Automatic</option>
                <option value="spark">Spark</option>
                <option value="duckdb">DuckDB</option>
              </select>
            </label>
            <button type="button" className="card px-3 py-1" aria-expanded={exporting} onClick={() => setExporting(!exporting)}>Export…</button>
          </div>
          {exporting && <ExportDialog dashboardId={dashboard.id} state={state} onClose={() => setExporting(false)} />}
          <div className="flex flex-wrap items-start gap-3">
            <FilterBar spec={dashboard.spec} state={state} choices={choices} onAction={act} />
            <GrainSwitch spec={dashboard.spec} state={state} onAction={act} />
          </div>
          <AskPanel dashboardId={dashboard.id} disabled={readOnly || broken} onApply={applyProposal} />
          <ChipRow spec={dashboard.spec} state={state} onAction={act} />
          <Canvas spec={dashboard.spec} grain={state.grain} results={run?.tiles ?? {}} updating={updating} onPick={(tile, label, additive) => act({ type: additive ? 'toggle' : 'click', tile, value: label })} onLayout={readOnly ? undefined : saveLayout} />
        </>
      )}
    </main>
  )
}

// Shown until the dashboard arrives: the outline of what is coming, so the page is never blank.
function OpeningSkeleton() {
  return (
    <div role="status" aria-live="polite" className="grid gap-3">
      <div className="flex items-center gap-4 text-sm text-[var(--muted)]">
        <Helix />
        <p>Opening your dashboard</p>
      </div>
      <div aria-hidden className="grid gap-3">
        <div className="skeleton h-9 w-2/3 rounded-full" />
        <div className="grid grid-cols-3 gap-3">
          {[0, 1, 2].map((n) => (
            <div key={n} className="skeleton h-28 rounded-xl" style={{ animationDelay: `${n * 120}ms` }} />
          ))}
        </div>
        <div className="grid grid-cols-2 gap-3">
          {[0, 1].map((n) => (
            <div key={n} className="skeleton h-72 rounded-xl" style={{ animationDelay: `${360 + n * 120}ms` }} />
          ))}
        </div>
      </div>
    </div>
  )
}

// Two strands that twist around each other, with a rung between them where they cross the middle.
function Helix() {
  return (
    <span aria-hidden className="helix">
      {Array.from({ length: 14 }, (_, i) => (
        <span key={i} className="helix-col" style={{ '--i': i } as React.CSSProperties}>
          <i className="helix-rung" />
          <i className="helix-dot helix-a" />
          <i className="helix-dot helix-b" />
        </span>
      ))}
    </span>
  )
}
