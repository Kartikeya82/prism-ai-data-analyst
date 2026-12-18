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
  page_note?: string // a dashboard of several pages: the file holds the page on show only
}

export function Summary({ info }: { info: Contents }) {
  return (
    <div className="grid gap-2 text-sm">
      <p className="font-medium">{info.mode === 'aggregated' ? 'Summary file: no rows of the data.' : 'File with the data: the rows are inside.'}</p>
      <ul className="list-disc pl-5">{info.contains.map((c) => <li key={c}>{c}</li>)}</ul>
      {info.rows !== null && <p>{info.rows.toLocaleString()} rows, about {info.megabytes} MB (limit {info.limit_megabytes} MB).</p>}
      {info.warning && <p role="alert" className="card p-2">{info.warning}</p>}
      {info.page_note && <p>{info.page_note}</p>}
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

// The Power BI project: can it be made, and if not, why (the reasons come from the server).
export function PowerBiPart({ dashboardId }: { dashboardId: string }) {
  const url = `/api/studio/dashboards/${dashboardId}/export/powerbi`
  const [info, setInfo] = useState<{ source_megabytes: number; limit_megabytes: number; left_out?: string[] } | null>(null)
  const [why, setWhy] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let live = true
    postJson(url, { dry_run: true }).then((got) => live && (setInfo(got), setWhy(''))).catch((e: Error) => live && (setInfo(null), setWhy(e.message)))
    return () => { live = false }
  }, [url])
  const download = async () => {
    setBusy(true)
    try {
      const response = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
      if (!response.ok) throw new Error((await response.json().catch(() => null))?.detail ?? 'The export failed.')
      const link = document.createElement('a')
      link.href = URL.createObjectURL(await response.blob())
      link.download = /filename="([^"]+)"/.exec(response.headers.get('Content-Disposition') ?? '')?.[1] ?? 'dashboard-powerbi.zip'
      link.click()
      URL.revokeObjectURL(link.href)
    } catch (e) {
      setWhy((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="grid gap-2 border-t pt-3 text-sm" aria-label="Power BI project">
      <p className="font-medium">Power BI project (a zip with the rows inside)</p>
      {info && <p>The file's rows are about {info.source_megabytes} MB (limit {info.limit_megabytes} MB). Opens in Power BI Desktop as a .pbip project; the README in the zip says how.</p>}
      {info?.left_out && info.left_out.length > 0 && (
        <div>
          <p>Left out of the Power BI report:</p>
          <ul className="list-disc pl-5">{info.left_out.map((line) => <li key={line}>{line}</li>)}</ul>
        </div>
      )}
      {why && !info && <p role="alert" className="font-medium">This dashboard cannot be exported to Power BI as it is. Remove or change the tiles below (Undo brings them back), then open Export again.</p>}
      {why && <p role="alert">{why}</p>}
      <div><button type="button" className="card px-3 py-1" disabled={busy || !info} onClick={() => void download()}>{busy ? 'Making the project…' : 'Download Power BI project'}</button></div>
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
    <section role="dialog" aria-label="Export" className="card grid gap-3 p-4">
      <fieldset className="grid gap-1 text-sm">
        <legend className="font-medium">Export as one HTML file</legend>
        <label><input type="radio" name="mode" checked={mode === 'aggregated'} onChange={() => setMode('aggregated')} /> Summary (no rows of the data)</label>
        <label><input type="radio" name="mode" checked={mode === 'include_data'} onChange={() => setMode('include_data')} /> Include the data (the rows as filtered now)</label>
      </fieldset>
      {info ? <Summary info={info} /> : !error && <p className="text-sm">Working out what the file would hold…</p>}
      {error && <p role="alert" className="text-sm">{error}</p>}
      <PowerBiPart dashboardId={dashboardId} />
      <div className="flex gap-2 text-sm">
        <button type="button" className="card px-3 py-1" disabled={busy || !info?.allowed} onClick={() => void download()}>{busy ? 'Making the file…' : 'Export'}</button>
        <button type="button" className="card px-3 py-1" onClick={onClose}>Close</button>
      </div>
    </section>
  )
}
