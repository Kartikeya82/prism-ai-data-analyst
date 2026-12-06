import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { postJson, request } from '../api'
import { ErrorCard } from './ErrorCard'
import type { Dataset } from './FileUpload'

type Diff = { added: string[]; removed: string[]; changed: { column: string; from: string; to: string }[] }
type Arrival = { id: number; dataset_id: string | null; name: string; at: string; rows: number | null; diff: Diff | null; error: string | null }
type Source = { id: string; kind: 'folder' | 'api'; target: string; interval: number | null }

const REFRESH_MS = 5000
const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })

function Changes({ diff }: { diff: Diff | null }) {
  if (!diff) return <span className="text-muted">First file from here</span>
  const { added, removed, changed } = diff
  if (!added.length && !removed.length && !changed.length) return <span className="text-muted">Same columns as before</span>
  return (
    <span>
      <strong>Columns changed.</strong>
      {added.length > 0 && <span> Added: {added.join(', ')}.</span>}
      {removed.length > 0 && <span> Removed: {removed.join(', ')}.</span>}
      {changed.map((c) => (
        <span key={c.column}>
          {' '}
          {c.column} changed from {c.from} to {c.to}.
        </span>
      ))}
    </span>
  )
}

// Folders that Prism watches and APIs that it polls: whatever arrives becomes a dataset to ask about.
export function SourcesPanel({ onOpen }: { onOpen: (dataset: Dataset) => void }) {
  const [sources, setSources] = useState<Source[]>([])
  const [arrivals, setArrivals] = useState<Record<string, Arrival[]>>({})
  const [path, setPath] = useState('')
  const [url, setUrl] = useState('')
  const [interval, setInterval_] = useState(60)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [mode, setMode] = useState<'folder' | 'api'>('folder')

  const load = useCallback(
    () =>
      request('/sources')
        .then(async ({ sources: found }: { sources: Source[] }) => {
          const lists = await Promise.all(found.map((s) => request(`/sources/${s.id}/events`).then((body: { events: Arrival[] }) => [s.id, body.events] as const)))
          setSources(found)
          setArrivals(Object.fromEntries(lists))
        })
        .catch(() => {
          /* the backend may be restarting; the next refresh tries again */
        }),
    [],
  )
  useEffect(() => {
    load()
    const timer = setInterval(load, REFRESH_MS)
    return () => clearInterval(timer)
  }, [load])

  const watch = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await postJson('/sources/folder', { path })
      setPath('')
      await load()
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const poll = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await postJson('/sources/api', { url, interval })
      setUrl('')
      await load()
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const stop = async (id: string) => {
    await request(`/sources/${id}`, { method: 'DELETE' }).catch(() => null)
    load()
  }
  const open = async (arrival: Arrival) => {
    setError(null)
    try {
      const one = await request(`/datasets/${arrival.dataset_id}`)
      onOpen({ ...one, preview: await request(`/datasets/${arrival.dataset_id}/preview`) })
    } catch (failure) {
      setError((failure as Error).message)
    }
  }

  return (
    <details className="py-3 text-sm">
      <summary className="cursor-pointer font-semibold">Live sources{sources.length > 0 && ` (${sources.length})`}</summary>
      <ul className="mt-3 grid gap-3 empty:hidden">
        {sources.map((source) => (
          <li key={source.id} className="rounded-lg border border-line bg-soft p-2">
            <div className="flex items-start gap-2">
              <p className="min-w-0 flex-1 break-all font-mono text-xs">
                {source.target}
                {source.interval && <span className="block font-sans text-muted">every {source.interval} seconds</span>}
              </p>
              <button type="button" onClick={() => stop(source.id)} aria-label={`Stop ${source.kind === 'api' ? 'polling' : 'watching'} ${source.target}`} className="min-h-8 shrink-0 cursor-pointer rounded px-2 text-xs text-muted hover:text-ink">
                Stop
              </button>
            </div>
            <ul aria-live="polite" className="mt-2 grid gap-2">
              {(arrivals[source.id] ?? []).length === 0 && <li className="text-xs text-muted">Waiting for a file.</li>}
              {(arrivals[source.id] ?? []).map((a) => (
                <li key={a.id} className="text-xs">
                  <p className="font-semibold break-all">
                    {a.name} <span className="font-normal text-muted">{time(a.at)}</span>
                  </p>
                  {a.error ? <p className="text-muted">{a.error}</p> : <p className="text-muted">{a.rows?.toLocaleString()} rows. <Changes diff={a.diff} /></p>}
                  {a.dataset_id && (
                    <button type="button" onClick={() => open(a)} className="mt-1 min-h-8 cursor-pointer rounded border border-line bg-card px-2 font-semibold hover:border-accent">
                      Ask about this file
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>

      <div role="group" aria-label="Kind of source" className="mt-3 grid grid-cols-2 gap-1 rounded-lg border border-line bg-soft p-1">
        {(['folder', 'api'] as const).map((kind) => (
          <button key={kind} type="button" aria-pressed={mode === kind} onClick={() => { setMode(kind); setError(null) }} className="min-h-9 cursor-pointer rounded-md text-xs font-semibold text-muted aria-pressed:bg-card aria-pressed:text-ink">
            {kind === 'folder' ? 'Folder' : 'API'}
          </button>
        ))}
      </div>
      {mode === 'folder' ? (
        <form onSubmit={watch} className="mt-2 grid gap-2">
          <p className="text-xs text-muted">New CSV, Parquet or JSON files in this folder are loaded for you.</p>
          <label className="grid gap-1">
            <span className="sr-only">Folder to watch</span>
            <input required value={path} onChange={(e) => setPath(e.target.value)} placeholder="C:\data\inbox" spellCheck={false} className="min-h-11 w-full rounded-lg border border-line bg-soft px-3 font-mono text-xs" />
          </label>
          <button type="submit" disabled={busy} className="min-h-11 cursor-pointer rounded-lg border border-line bg-card px-3 font-semibold hover:border-accent disabled:cursor-wait disabled:opacity-60">
            Watch this folder
          </button>
        </form>
      ) : (
        <form onSubmit={poll} className="mt-2 grid gap-2">
          <p className="text-xs text-muted">Read with a plain GET, no login sent. The data stays on this computer.</p>
          <label className="grid gap-1">
            <span className="sr-only">API address</span>
            <input required value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://example.com/api/orders" spellCheck={false} className="min-h-11 w-full rounded-lg border border-line bg-soft px-3 font-mono text-xs" />
          </label>
          <label className="flex items-center gap-2">
            <span className="shrink-0 text-xs font-semibold text-muted">Every</span>
            <select value={interval} onChange={(e) => setInterval_(Number(e.target.value))} className="min-h-11 min-w-0 flex-1 rounded-lg border border-line bg-soft px-3 text-sm">
              {[10, 30, 60, 300, 3600].map((s) => (
                <option key={s} value={s}>
                  {s < 60 ? `${s} seconds` : s < 3600 ? `${s / 60} ${s === 60 ? 'minute' : 'minutes'}` : '1 hour'}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" disabled={busy} className="min-h-11 cursor-pointer rounded-lg border border-line bg-card px-3 font-semibold hover:border-accent disabled:cursor-wait disabled:opacity-60">
            Poll this address
          </button>
        </form>
      )}
      {error && <ErrorCard title="That did not work" message={error} />}
    </details>
  )
}
