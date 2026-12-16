import { useEffect, useState } from 'react'
import { postJson, request } from '../api'
import Canvas from './Canvas'
import type { Dashboard, Run, StudioState } from './types'

// Prism Studio. Week 2: four tile types on a grid. Filters, grain and layout editing come in Week 3.

const BASE = '/api/studio'
const EMPTY: StudioState = { filters: {}, selections: {} }

export default function StudioPage() {
  const [datasetId, setDatasetId] = useState(() => new URLSearchParams(location.search).get('dataset') ?? '')
  const [datasets, setDatasets] = useState<{ dataset_id: string; name: string }[]>([])
  const [dashboard, setDashboard] = useState<Dashboard | null>(null)
  const [state, setState] = useState<StudioState>(EMPTY)
  const [run, setRun] = useState<Run | null>(null)
  const [options, setOptions] = useState<string[]>([])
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
      .then((body: Dashboard) => live && (setDashboard(body), setState(EMPTY), setOptions([])))
      .catch((e: Error) => live && setError(e.message))
    return () => { live = false }
  }, [datasetId])

  const filter = dashboard?.spec.filters.find((f) => f.kind === 'category')

  useEffect(() => {
    if (!dashboard || dashboard.compatibility.state === 'Broken') return
    let live = true
    ;(async () => {
      try {
        const started = await postJson(`${BASE}/dashboards/${dashboard.id}/run`, { state })
        for (;;) {
          const got: Run = await request(`${BASE}/runs/${started.run_id}`)
          if (!live) return
          setRun(got)
          if (got.status !== 'running') {
            // The filter's choices are the groups of an unfiltered run of the bar on the same column.
            const bars = dashboard.spec.tiles.find((x) => x.kind === 'bar')
            const rows = bars && got.tiles[bars.id]?.rows
            if (rows && Object.keys(state.filters).length + Object.keys(state.selections).length === 0) {
              setOptions(rows.map((r) => String(r[0])).sort())
            }
            break
          }
          await new Promise((r) => setTimeout(r, 250))
        }
      } catch (e) {
        if (live) setError((e as Error).message)
      }
    })()
    return () => { live = false }
  }, [dashboard, state])

  const pickGroup = (tile: string, label: string) => {
    const only = state.selections[tile]?.length === 1 && state.selections[tile][0] === label
    const selections = { ...state.selections }
    if (only) delete selections[tile]
    else selections[tile] = [label]
    setState({ ...state, selections })
  }
  const pickFilter = (value: string) => {
    if (!filter) return
    const filters = { ...state.filters }
    if (value) filters[filter.id] = [value]
    else delete filters[filter.id]
    setState({ ...state, filters })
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
      {dashboard?.compatibility.state === 'Broken' && <p role="alert">The data no longer has: {dashboard.compatibility.missing.join(', ')}.</p>}
      {filter && (
        <label className="text-sm">
          {filter.field}{' '}
          <select value={state.filters[filter.id]?.[0] ?? ''} onChange={(e) => pickFilter(e.target.value)}>
            <option value="">All</option>
            {options.map((o) => <option key={o}>{o}</option>)}
          </select>
        </label>
      )}
      {dashboard && <Canvas spec={dashboard.spec} results={run?.tiles ?? {}} updating={run?.status === 'running'} onPick={pickGroup} />}
    </main>
  )
}
