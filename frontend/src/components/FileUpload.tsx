import { useRef, useState, type ChangeEvent, type FormEvent } from 'react'
import { postJson, request } from '../api'
import { ErrorCard } from './ErrorCard'

export type ColumnType = 'numeric' | 'categorical' | 'datetime' | 'boolean'

export type Schema = {
  columns: { name: string; type: ColumnType; null_count: number }[]
  row_count: number
  file_size: number
}

// An uploaded file (dataset_id) or one table of a SQLite database (database).
export type Dataset = {
  dataset_id?: string
  database?: { path: string; name: string; table: string; left_out: string[] }
  // A PostgreSQL table, of which a random sample was saved.
  sample?: { database: string; table: string; sampled_rows: number; whole_table: boolean; left_out: string[] }
  name: string
  schema: Schema
  preview: { columns: string[]; rows: unknown[][] }
}

export const datasetKey = (dataset: Dataset) => dataset.dataset_id ?? `${dataset.database?.path}::${dataset.database?.table}`

// A table the backend has loaded but that is not on screen yet.
export type Loaded = { dataset_id: string; name: string; schema: Schema }

export const openLoaded = async (table: Loaded): Promise<Dataset> => ({ ...table, preview: await request(`/datasets/${table.dataset_id}/preview`) })

const MAX_BYTES = 200 * 1024 * 1024

export function FileUpload({ again, onLoad }: { again: boolean; onLoad: (dataset: Dataset) => void }) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<{ name: string; message: string } | null>(null)
  // Several tables (files, or sheets of a workbook) wait here until one is chosen.
  const [choice, setChoice] = useState<{ tables: Loaded[]; notes: string[] } | null>(null)

  const open = async (table: Loaded) => {
    try {
      onLoad(await openLoaded(table))
    } catch (failure) {
      setError({ name: table.name, message: (failure as Error).message })
    }
  }

  const [path, setPath] = useState('')

  // A Parquet file too big to upload is used where it is: only its footer is read.
  const byPath = async (event: FormEvent) => {
    event.preventDefault()
    setError(null)
    setChoice(null)
    setBusy(path.trim())
    try {
      const table = await postJson('/datasets/register', { path: path.trim() })
      setPath('')
      await open(table)
    } catch (failure) {
      setError({ name: path.trim(), message: (failure as Error).message })
    }
    setBusy(null)
  }

  const load = async (event: ChangeEvent<HTMLInputElement>) => {
    const files = [...(event.target.files ?? [])]
    event.target.value = '' // so that the same file can be chosen again
    if (!files.length) return
    setError(null)
    setChoice(null)
    const tables: Loaded[] = []
    const notes: string[] = []
    for (const file of files) {
      // Checked here too: a refusal in the middle of a large upload often arrives as a network error.
      if (file.size > MAX_BYTES) {
        setError({ name: file.name, message: 'The file is over the 200 MB limit.' })
        continue
      }
      setBusy(file.name)
      try {
        const body = new FormData()
        body.append('file', file)
        const uploaded = await request('/datasets/upload', { method: 'POST', body })
        if (uploaded.sheets) {
          tables.push(...uploaded.sheets)
          notes.push(...uploaded.skipped.map((s: { sheet: string; reason: string }) => `Sheet ${s.sheet} of ${file.name} was left out. ${s.reason}`))
        } else tables.push(uploaded)
      } catch (failure) {
        setError({ name: file.name, message: (failure as Error).message })
      }
    }
    setBusy(null)
    if (tables.length === 1 && !notes.length) await open(tables[0])
    else if (tables.length) setChoice({ tables, notes })
  }

  return (
    <div className="mt-3">
      <input ref={input} type="file" accept=".csv,.xlsx,.parquet,.json" multiple onChange={load} hidden />
      <button
        type="button"
        disabled={busy !== null}
        onClick={() => input.current?.click()}
        className="cta min-h-11 w-full cursor-pointer rounded-lg border border-line bg-card px-4 text-sm font-semibold disabled:cursor-wait disabled:text-muted"
      >
        {again ? 'Load another file' : 'Load a file'}
      </button>
      <p aria-live="polite" className="mt-2 text-center text-xs break-words text-muted">
        {busy ? `Reading ${busy}…` : 'CSV, Excel (.xlsx), Parquet or JSON, up to 200 MB each. Copied to .prism/ in the project folder, nowhere else.'}
      </p>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-center text-xs font-semibold text-muted hover:text-ink">Too big to upload? Open a Parquet file by its path</summary>
        <form onSubmit={byPath} className="mt-2 grid gap-2">
          <input
            value={path}
            onChange={(event) => setPath(event.target.value)}
            aria-label="Full path to the .parquet file"
            placeholder="D:\data\orders.parquet"
            spellCheck={false}
            className="min-h-11 w-full rounded-lg border border-line bg-soft px-3 font-mono text-[0.8125rem] text-ink placeholder:text-muted"
          />
          <button type="submit" disabled={busy !== null || !path.trim()} className="cta min-h-11 cursor-pointer rounded-lg border border-line bg-card px-4 font-semibold disabled:cursor-not-allowed disabled:text-muted">
            Open where it is
          </button>
          <p className="text-xs text-muted">The file stays where it is: nothing is copied or loaded, only its footer is read. Questions run on Spark when it would not fit in memory.</p>
        </form>
      </details>
      {choice && (
        <div className="card mt-3 p-3">
          <p className="text-sm font-semibold">{choice.tables.length} tables loaded. Which first?</p>
          <ul className="mt-2 grid gap-2">
            {choice.tables.map((table) => (
              <li key={table.dataset_id}>
                <button type="button" onClick={() => open(table)} className="min-h-11 w-full cursor-pointer rounded-lg border border-line bg-soft px-3 py-2 text-left text-sm hover:border-accent">
                  <span className="block font-semibold break-words">{table.name}</span>
                  <span className="text-muted">
                    {table.schema.row_count.toLocaleString('en-US')} rows, {table.schema.columns.length} columns
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {choice.notes.map((note) => (
            <p key={note} className="mt-2 text-sm break-words text-muted">
              {note}
            </p>
          ))}
          <p className="mt-2 text-xs text-muted">The others can be opened or combined from the table you choose.</p>
        </div>
      )}
      {error && <ErrorCard title={`Couldn’t load ${error.name}`} message={error.message} />}
    </div>
  )
}
