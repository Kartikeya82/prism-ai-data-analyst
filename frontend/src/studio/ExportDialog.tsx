import { useEffect, useState } from 'react'
import { postJson } from '../api'
import type { StudioState } from './types'

// Saving the dashboard as one HTML file. The dialog says which mode is chosen and what is inside it
// before anything is written; including the rows carries a warning and a size limit.

export type Contents = {
  mode: 'aggregated' | 'include_data'
  contains: string[]
  views: number
  unavailable: { filter: string; field: string; reason: string }[]
  rows: number | null
  megabytes: number | null
  limit_megabytes: number
  warning: string | null
  allowed: boolean
}

export function Summary({ info }: { info: Contents }) {
  return (
    <div className="grid gap-2 text-sm">
      <p className="font-medium">{info.mode === 'aggregated' ? 'Summary file: no rows of the data.' : 'File with the data: the rows are inside.'}</p>
      <ul className="list-disc pl-5">{info.contains.map((c) => <li key={c}>{c}</li>)}</ul>
      {info.rows !== null && <p>{info.rows.toLocaleString()} rows, about {info.megabytes} MB (limit {info.limit_megabytes} MB).</p>}
      {info.warning && <p role="alert" className="card p-2">{info.warning}</p>}
      {!info.allowed && <p role="alert">The rows are over the size limit. Narrow the filters, or choose the summary file.</p>}
      {info.unavailable.length > 0 && (
        <div>
          <p>Not available in the file:</p>
          <ul className="list-disc pl-5">{info.unavailable.map((u) => <li key={u.filter}>{u.field}: {u.reason}</li>)}</ul>
        </div>
      )}
    </div>
  )
}

export default function ExportDialog({ dashboardId, state, onClose }: { dashboardId: string; state: StudioState; onClose: () => void }) {
  const [mode, setMode] = useState<Contents['mode']>('aggregated')
  const [info, setInfo] = useState<Contents | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const url = `/api/studio/dashboards/${dashboardId}/export/html`

  useEffect(() => {
    let live = true
    postJson(url, { mode, state, dry_run: true })
      .then((got) => live && (setInfo(got), setError('')))
      .catch((e: Error) => live && (setInfo(null), setError(e.message)))
    return () => { live = false }
  }, [url, mode, state])

  const download = async () => {
    setBusy(true)
    setError('')
    try {
      const response = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode, state }) })
      if (!response.ok) throw new Error((await response.json().catch(() => null))?.detail ?? 'The export failed.')
      const link = document.createElement('a')
      link.href = URL.createObjectURL(await response.blob())
      link.download = /filename="([^"]+)"/.exec(response.headers.get('Content-Disposition') ?? '')?.[1] ?? 'dashboard.html'
      link.click()
      URL.revokeObjectURL(link.href)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section role="dialog" aria-label="Export as HTML" className="card grid gap-3 p-4">
      <fieldset className="grid gap-1 text-sm">
        <legend className="font-medium">Export as one HTML file</legend>
        <label><input type="radio" name="mode" checked={mode === 'aggregated'} onChange={() => setMode('aggregated')} /> Summary (no rows of the data)</label>
        <label><input type="radio" name="mode" checked={mode === 'include_data'} onChange={() => setMode('include_data')} /> Include the data (the rows as filtered now)</label>
      </fieldset>
      {info ? <Summary info={info} /> : !error && <p className="text-sm">Working out what the file would hold…</p>}
      {error && <p role="alert" className="text-sm">{error}</p>}
      <div className="flex gap-2 text-sm">
        <button type="button" className="card px-3 py-1" disabled={busy || !info?.allowed} onClick={() => void download()}>{busy ? 'Making the file…' : 'Export'}</button>
        <button type="button" className="card px-3 py-1" onClick={onClose}>Close</button>
      </div>
    </section>
  )
}
