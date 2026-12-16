import { useEffect, useState } from 'react'
import { postJson, request } from '../api'
import Canvas from './Canvas'
import ChipRow from './ChipRow'
import FilterBar from './FilterBar'
import GrainSwitch from './GrainSwitch'
import { type Action, apply } from './interactions'
import { decodeState, encodeState } from './statelink'
import type { Choices, Dashboard, Place, Run, StudioState } from './types'

// Prism Studio. Week 3: filters, clicking to cross-filter, the grain switch, moving and resizing tiles.

const BASE = '/api/studio'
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
  useEffect(() => {
    if (!id || broken) return
    let live = true
    ;(async () => {
      try {
        const started = await postJson(`${BASE}/dashboards/${id}/run`, { state })
        for (;;) {
          const got: Run = await request(`${BASE}/runs/${started.run_id}`)
          if (!live) return
          setRun(got)
          if (got.status !== 'running') break
          await new Promise((r) => setTimeout(r, 250))
        }
      } catch (e) {
        if (live) setError((e as Error).message)
      }
    })()
    return () => { live = false }
  }, [id, broken, state])

  const act = (action: Action) => setState((now) => apply(now, action))

  // A layout change is saved when the drag is released; if it is refused the old layout comes back.
  const saveLayout = async (layout: Place[]) => {
    if (!dashboard) return
    const before = dashboard
    setDashboard({ ...dashboard, spec: { ...dashboard.spec, layout } })
    try {
      await request(`${BASE}/dashboards/${dashboard.id}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...dashboard.spec, layout }) })
    } catch (e) {
      setDashboard(before)
      setError((e as Error).message)
    }
  }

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
      {error && <p role="alert">{error}</p>}
      {dashboard && (
        <p className="text-sm text-[var(--muted)]">
          Data version {run?.dataset_version ?? dashboard.dataset_version} · engine {run?.engine ?? dashboard.engine} · {dashboard.compatibility.state}
        </p>
      )}
      {broken && <p role="alert">The data no longer has: {dashboard?.compatibility.missing.join(', ')}.</p>}
      {dashboard && (
        <>
          <div className="flex flex-wrap items-start gap-3">
            <FilterBar spec={dashboard.spec} state={state} choices={choices} onAction={act} />
            <GrainSwitch spec={dashboard.spec} state={state} onAction={act} />
          </div>
          <ChipRow spec={dashboard.spec} state={state} onAction={act} />
          <Canvas spec={dashboard.spec} results={run?.tiles ?? {}} updating={run?.status === 'running'} onPick={(tile, label, additive) => act({ type: additive ? 'toggle' : 'click', tile, value: label })} onLayout={saveLayout} />
        </>
      )}
    </main>
  )
}
