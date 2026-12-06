import { useCallback, useEffect, useState } from 'react'
import { postJson, request } from '../api'
import { ErrorCard } from './ErrorCard'
import type { Dataset } from './FileUpload'

type Batch = { batch_id: number; at: string; rows: number; latency_s: number | null; schema_drift: boolean; new_fields: string[] }
type Summary = { batches: Batch[]; total_batches: number; total_rows: number; seconds_since_last: number | null; running: boolean; schema_drift: boolean; new_fields: string[]; delta_ready: boolean }

const REFRESH_MS = 5000

// Rows per batch as a small line: one point for each recent batch.
function Spark({ batches }: { batches: Batch[] }) {
  if (batches.length < 2) return null
  const top = Math.max(...batches.map((b) => b.rows), 1)
  const points = batches.map((b, i) => `${(i / (batches.length - 1)) * 100},${28 - (b.rows / top) * 26}`).join(' ')
  return (
    <svg viewBox="0 0 100 30" preserveAspectRatio="none" role="img" aria-label={`Rows in each of the last ${batches.length} batches, up to ${top}`} className="mt-2 h-10 w-full">
      <polyline points={points} fill="none" className="stroke-accent" strokeWidth="1.5" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
    </svg>
  )
}

// What the Kafka stream has brought in: batch by batch, as it arrives.
export function StreamPanel({ onOpen }: { onOpen: (dataset: Dataset) => void }) {
  const [summary, setSummary] = useState<Summary | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => request('/stream/summary').then(setSummary, () => {}), [])
  useEffect(() => {
    load()
    const timer = setInterval(load, REFRESH_MS)
    return () => clearInterval(timer)
  }, [load])

  const ask = async () => {
    setBusy(true)
    setError(null)
    try {
      const made = await postJson('/stream/snapshot', {})
      onOpen({ ...made, preview: await request(`/datasets/${made.dataset_id}/preview`) })
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const last = summary?.batches[summary.batches.length - 1]
  return (
    <details className="mt-4 border-t border-line pt-3 text-sm">
      <summary className="cursor-pointer font-semibold">Live stream{summary?.running && <span className="ml-2 rounded-full bg-accent px-2 py-0.5 text-xs font-bold text-on-accent">live</span>}</summary>
      {summary && summary.total_batches === 0 && <p className="mt-2 text-xs text-muted">No batches yet. Start Kafka and the consumer (see the README), then send events.</p>}
      {summary && summary.total_batches > 0 && (
        <div aria-live="polite" className="mt-2">
          <p className="text-xs text-muted">
            {summary.running ? `Last batch ${summary.seconds_since_last} s ago.` : 'No batch for over a minute: the stream has stopped.'}
          </p>
          <dl className="mt-2 grid grid-cols-3 gap-2 text-xs">
            <div>
              <dt className="text-muted">Rows</dt>
              <dd className="text-base font-semibold tabular-nums">{summary.total_rows.toLocaleString()}</dd>
            </div>
            <div>
              <dt className="text-muted">Batches</dt>
              <dd className="text-base font-semibold tabular-nums">{summary.total_batches}</dd>
            </div>
            <div>
              <dt className="text-muted">Latency</dt>
              <dd className="text-base font-semibold tabular-nums">{last?.latency_s != null ? `${last.latency_s.toFixed(1)} s` : '–'}</dd>
            </div>
          </dl>
          <Spark batches={summary.batches} />
          {summary.schema_drift ? (
            <p role="status" className="mt-2 rounded-lg border border-accent p-2 text-xs">
              <strong>Schema drift.</strong> New field{summary.new_fields.length === 1 ? '' : 's'} in a recent batch: {summary.new_fields.join(', ')}.
            </p>
          ) : (
            <p className="mt-2 text-xs text-muted">The fields are as expected.</p>
          )}
          <p className="mt-2 text-xs text-muted">Each batch is also recorded in MLflow.</p>
          <button type="button" onClick={ask} disabled={busy || !summary.delta_ready} className="mt-2 min-h-11 w-full cursor-pointer rounded-lg border border-line bg-card px-3 font-semibold hover:border-accent disabled:cursor-wait disabled:opacity-60">
            {busy ? 'Reading the table…' : 'Ask about this stream'}
          </button>
          {error && <ErrorCard title="That did not work" message={error} />}
        </div>
      )}
    </details>
  )
}
