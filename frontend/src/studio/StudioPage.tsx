import { useEffect, useState } from 'react'
import { postJson, request } from '../api'

// Prism Studio, Week 1: the prototype gate. One total, one bar chart, one filter, no styling.
// Anything that looks unfinished here is meant to be; Week 2 builds the real tiles.

type Check = { name: string; ok: boolean; detail: string }
type Tile = {
  tile_id: string
  kind: 'kpi' | 'bar'
  title: string
  status: 'done' | 'failed'
  level: string
  checks: Check[]
  value?: number
  rows?: [string, number][]
  highlight?: string[]
  error?: string
}
type Run = { status: 'running' | 'done' | 'failed'; tiles: Record<string, Tile>; engine: string; dataset_version: string; error?: string }
type Spec = { filters: { id: string; field: string; kind: string }[]; dimensions: { id: string; field: string }[]; tiles: { id: string; kind: string; dimension?: string }[] }
type Dashboard = { id: string; spec: Spec; compatibility: { state: string; missing: string[] }; dataset_version: string; engine: string }
type State = { filters: Record<string, string[]>; selections: Record<string, string[]> }

const BASE = '/api/studio'
const number = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 2 })

export default function StudioPage() {
  const [datasetId, setDatasetId] = useState(() => new URLSearchParams(location.search).get('dataset') ?? '')
  const [datasets, setDatasets] = useState<{ dataset_id: string; name: string }[]>([])
  const [dashboard, setDashboard] = useState<Dashboard | null>(null)
  const [state, setState] = useState<State>({ filters: {}, selections: {} })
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
    postJson(`${BASE}/dashboards`, { dataset_id: datasetId })
      .then((body: Dashboard) => live && (setDashboard(body), setState({ filters: {}, selections: {} }), setOptions([])))
      .catch((e: Error) => live && setError(e.message))
    return () => { live = false }
  }, [datasetId])

  const filter = dashboard?.spec.filters.find((f) => f.kind === 'category')
  const bar = dashboard?.spec.tiles.find((t) => t.kind === 'bar')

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
              setOptions(rows.map(([label]) => label).sort())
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

  const click = (value: string) => {
    if (!bar) return
    const only = state.selections[bar.id]?.length === 1 && state.selections[bar.id][0] === value
    const selections = { ...state.selections }
    if (only) delete selections[bar.id]
    else selections[bar.id] = [value]
    setState({ ...state, selections })
  }
  const pick = (value: string) => {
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

  const tiles = dashboard?.spec.tiles.map((t) => run?.tiles[t.id]).filter((t): t is Tile => !!t) ?? []
  return (
    <main style={{ padding: 24, display: 'grid', gap: 16, maxWidth: 720 }}>
      <h1>Prism Studio</h1>
      {error && <p role="alert">{error}</p>}
      {dashboard && (
        <p>
          Data version {run?.dataset_version ?? dashboard.dataset_version} · engine {run?.engine ?? dashboard.engine} · {dashboard.compatibility.state}
        </p>
      )}
      {dashboard?.compatibility.state === 'Broken' && (
        <p role="alert">The data no longer has: {dashboard.compatibility.missing.join(', ')}.</p>
      )}
      {filter && (
        <label>
          {filter.field}{' '}
          <select value={state.filters[filter.id]?.[0] ?? ''} onChange={(e) => pick(e.target.value)}>
            <option value="">All</option>
            {options.map((o) => <option key={o}>{o}</option>)}
          </select>
        </label>
      )}
      {run?.status === 'running' && <p>Updating…</p>}
      {tiles.map((t) => (
        <section key={t.tile_id}>
          <h2>{t.title}</h2>
          {t.status === 'failed' && <p role="alert">{t.error}</p>}
          {t.kind === 'kpi' && t.value !== undefined && <p style={{ fontSize: 32 }}>{number(t.value)}</p>}
          {t.kind === 'bar' && t.rows && (
            <div style={{ display: 'grid', gap: 4 }}>
              {t.rows.map(([label, value]) => {
                const widest = Math.max(...t.rows!.map(([, v]) => Math.abs(v)), 1)
                const on = t.highlight?.includes(label)
                return (
                  <button
                    key={label}
                    onClick={() => click(label)}
                    aria-pressed={on}
                    style={{ display: 'flex', gap: 8, textAlign: 'left', fontWeight: on ? 700 : 400, opacity: t.highlight?.length && !on ? 0.5 : 1 }}
                  >
                    <span style={{ width: 90 }}>{label}</span>
                    <span style={{ background: 'var(--accent)', width: `${(Math.abs(value) / widest) * 300}px`, minHeight: 14 }} />
                    <span>{number(value)}</span>
                  </button>
                )
              })}
            </div>
          )}
          {t.status === 'done' && <small>{t.level}{t.checks.filter((c) => !c.ok).map((c) => ` · ${c.name}: ${c.detail}`)}</small>}
        </section>
      ))}
    </main>
  )
}
