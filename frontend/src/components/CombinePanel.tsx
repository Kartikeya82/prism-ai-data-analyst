import { useState } from 'react'
import { postJson, request } from '../api'
import type { Chat } from '../chats'
import type { Answer } from './AnswerView'
import { ErrorCard } from './ErrorCard'
import { openLoaded, type Dataset, type Loaded } from './FileUpload'
import { ensureSession, forgetSession, sessionOf } from './LiveChat'

type Mode = 'inner' | 'left' | 'outer'
type JoinPreview = {
  key: string | null
  reason: string | null
  candidates: { column: string; overlap: number }[]
  left_rows: number
  right_rows: number
  left_matched: number
  left_unmatched: number
  right_matched: number
  right_unmatched: number
  rows: Record<Mode, number>
  warnings: string[]
}
type StackPreview = { differences: { column: string; missing_from: string[]; types: Record<string, string> }[]; rows: number }
type Preview = { plan_id: string; names: string[] } & ({ kind: 'join' } & JoinPreview | { kind: 'stack' } & StackPreview)

export type Applied = Answer & { dataset: Omit<Dataset, 'preview'>; finding: string }
type Props = {
  chat: Chat
  onApplied: (question: string, response: Applied) => Promise<void>
  onOpen: (dataset: Dataset) => void
}

async function previewIn(chat: Chat, body: unknown) {
  try {
    return await postJson(`/sessions/${await ensureSession(chat.id, chat.dataset)}/combine`, body)
  } catch (failure) {
    if ((failure as { status?: number }).status !== 404) throw failure
    forgetSession(chat.id) // the backend restarted: one new conversation
    return postJson(`/sessions/${await ensureSession(chat.id, chat.dataset)}/combine`, body)
  }
}

const MODES: Record<Mode, string> = {
  inner: 'Only rows that match',
  left: 'Every row of the first table',
  outer: 'Every row of both',
}
const count = (n: number) => n.toLocaleString('en-US')
const button = 'min-h-11 cursor-pointer rounded-lg border border-line bg-soft px-4 py-2 text-sm font-semibold hover:border-accent disabled:cursor-not-allowed disabled:text-muted disabled:hover:border-line'

// Join or stack this table with others loaded earlier. Nothing is written until the user approves.
export function CombinePanel({ chat, onApplied, onOpen }: Props) {
  const datasetId = chat.dataset.dataset_id
  const [tables, setTables] = useState<Loaded[] | null>(null)
  const [picked, setPicked] = useState<string[]>([])
  const [preview, setPreview] = useState<Preview | null>(null)
  const [mode, setMode] = useState<Mode>('inner')
  const [gaps, setGaps] = useState<'drop' | 'fill_null'>('fill_null')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const run = async (work: () => Promise<void>) => {
    setBusy(true)
    setError(null)
    try {
      await work()
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const list = () => run(async () => setTables(((await request('/datasets')).datasets as Loaded[]).filter((t) => t.dataset_id !== datasetId)))
  const look = (kind: 'join' | 'stack', key?: string) =>
    run(async () => {
      setPreview(null)
      const found = await previewIn(chat, { kind, others: picked, key })
      setPreview({ ...found, kind } as Preview)
    })
  const apply = (planId: string, choice: { mode?: Mode; on_mismatch?: 'drop' | 'fill_null' }, question: string) =>
    run(async () => onApplied(question, await postJson(`/sessions/${sessionOf(chat.id)}/combine/${planId}`, choice)))
  const toggle = (id: string) => {
    setPreview(null)
    setPicked((before) => (before.includes(id) ? before.filter((other) => other !== id) : [...before, id]))
  }
  const missing = preview?.kind === 'stack' ? preview.differences.filter((d) => d.missing_from.length) : []

  return (
    <details className="card mt-3 p-5" onToggle={(event) => event.currentTarget.open && list()}>
      <summary className="cursor-pointer text-lg font-semibold">Combine with another table</summary>
      {tables?.length === 0 && <p className="mt-3 text-sm text-muted">Load a second file, or a workbook with several sheets, and it appears here.</p>}
      {tables && tables.length > 0 && (
        <>
          <ul className="mt-3 grid max-h-56 gap-2 overflow-y-auto">
            {tables.map((table) => (
              <li key={table.dataset_id}>
                <label className="flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border border-line bg-soft px-3 py-2 text-sm has-focus-visible:outline-2 has-focus-visible:outline-accent">
                  <input type="checkbox" checked={picked.includes(table.dataset_id)} onChange={() => toggle(table.dataset_id)} className="size-4 shrink-0 accent-[var(--color-accent)]" />
                  <span className="min-w-0">
                    <span className="block font-semibold break-words">{table.name}</span>
                    <span className="text-muted">
                      {count(table.schema.row_count)} rows: {table.schema.columns.map((c) => c.name).join(', ')}
                    </span>
                  </span>
                </label>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" className={button} disabled={busy || picked.length !== 1} onClick={() => look('join')}>
              Join side by side
            </button>
            <button type="button" className={button} disabled={busy || picked.length < 1} onClick={() => look('stack')}>
              Stack one under another
            </button>
            <button type="button" className={button} disabled={busy || picked.length !== 1} onClick={() => run(async () => onOpen(await openLoaded(tables.find((t) => t.dataset_id === picked[0])!)))}>
              Ask about it
            </button>
          </div>
        </>
      )}
      <p aria-live="polite" className="mt-2 text-sm text-muted">
        {busy ? 'Working…' : ''}
      </p>

      {preview?.kind === 'join' && (
        <div className="mt-2 text-sm">
          {preview.key && (
            <>
              <label className="flex flex-wrap items-center gap-2">
                <span className="font-semibold">Matching on</span>
                <select value={preview.key} disabled={busy} onChange={(event) => look('join', event.target.value)} className="min-h-11 rounded-lg border border-line bg-soft px-3">
                  {preview.candidates.map((c) => (
                    <option key={c.column} value={c.column}>
                      {c.column} ({Math.round(c.overlap * 100)}% of values shared)
                    </option>
                  ))}
                </select>
              </label>
              <ul className="mt-2 grid gap-1 text-muted">
                <li>
                  {preview.names[0]}: {count(preview.left_matched)} of {count(preview.left_rows)} rows match, {count(preview.left_unmatched)} do not.
                </li>
                <li>
                  {preview.names[1]}: {count(preview.right_matched)} of {count(preview.right_rows)} rows match, {count(preview.right_unmatched)} do not.
                </li>
              </ul>
              {preview.warnings.map((warning) => (
                <p key={warning} role="alert" className="mt-2 rounded-lg border border-line bg-soft p-3">
                  {warning}
                </p>
              ))}
              {!preview.reason && (
                <>
                  <fieldset className="mt-3 grid gap-1">
                    <legend className="font-semibold">Keep</legend>
                    {(Object.keys(MODES) as Mode[]).map((name) => (
                      <label key={name} className="flex min-h-9 cursor-pointer items-center gap-2">
                        <input type="radio" name="mode" checked={mode === name} onChange={() => setMode(name)} className="accent-[var(--color-accent)]" />
                        {MODES[name]}: {count(preview.rows[name])} rows
                      </label>
                    ))}
                  </fieldset>
                  <button type="button" className={`${button} mt-3`} disabled={busy} onClick={() => apply(preview.plan_id, { mode }, `Join with ${preview.names[1]}`)}>
                    Join the tables
                  </button>
                </>
              )}
            </>
          )}
          {preview.reason && <ErrorCard title="Can’t join these" message={preview.reason} />}
        </div>
      )}

      {preview?.kind === 'stack' && (
        <div className="mt-2 text-sm">
          <p>
            {count(preview.rows)} rows from {preview.names.length} tables, with a source_file column saying where each came from.
          </p>
          {preview.differences.length > 0 && (
            <ul className="mt-2 grid gap-1 text-muted">
              {preview.differences.map((d) => (
                <li key={d.column} className="break-words">
                  {d.column}:{' '}
                  {d.missing_from.length ? `not in ${d.missing_from.join(', ')}` : `different types (${Object.entries(d.types).map(([file, type]) => `${type} in ${file}`).join(', ')})`}
                </li>
              ))}
            </ul>
          )}
          {missing.length > 0 && (
            <fieldset className="mt-3 grid gap-1">
              <legend className="font-semibold">For columns not in every table</legend>
              {(['fill_null', 'drop'] as const).map((choice) => (
                <label key={choice} className="flex min-h-9 cursor-pointer items-center gap-2">
                  <input type="radio" name="gaps" checked={gaps === choice} onChange={() => setGaps(choice)} className="accent-[var(--color-accent)]" />
                  {choice === 'drop' ? 'Drop them' : 'Keep them, empty where missing'}
                </label>
              ))}
            </fieldset>
          )}
          <button type="button" className={`${button} mt-3`} disabled={busy} onClick={() => apply(preview.plan_id, { on_mismatch: missing.length ? gaps : 'fill_null' }, `Stack with ${preview.names.slice(1).join(', ')}`)}>
            Stack the tables
          </button>
        </div>
      )}
      {error && <ErrorCard title="Couldn’t do that" message={error} />}
    </details>
  )
}
