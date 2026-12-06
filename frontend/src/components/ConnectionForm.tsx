import { useState, type FormEvent } from 'react'
import { postJson } from '../api'
import { ErrorCard } from './ErrorCard'
import type { Dataset } from './FileUpload'

type Kind = 'sqlite' | 'postgres'
type Database = { kind: Kind; target: string; name: string; tables: { name: string; columns: { name: string; type: string }[] }[] }

const field = 'min-h-11 w-full rounded-lg border border-line bg-soft px-3 text-sm'

export function ConnectionForm({ onOpen }: { onOpen: (dataset: Dataset) => void }) {
  const [kind, setKind] = useState<Kind>('sqlite')
  const [target, setTarget] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [database, setDatabase] = useState<Database | null>(null)
  const [opening, setOpening] = useState<string | null>(null)
  const [openError, setOpenError] = useState<{ table: string; message: string } | null>(null)

  const connect = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setDatabase(null)
    setOpenError(null)
    try {
      const asked = { kind, target: target.trim() }
      // The target is kept with the result, since the box may be edited afterwards.
      setDatabase({ ...(await postJson('/connections', asked)), target: asked.target })
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const open = async (path: string, table: string) => {
    setOpening(table)
    setOpenError(null)
    try {
      onOpen(await postJson('/connections/sqlite/table', { path, table }))
    } catch (failure) {
      setOpenError({ table, message: (failure as Error).message })
    } finally {
      setOpening(null)
    }
  }

  return (
    <details className="mt-3 text-sm">
      <summary className="cursor-pointer rounded-lg px-1 py-2 font-semibold hover:text-accent">Connect a database</summary>
      <form onSubmit={connect} className="mt-2 grid gap-2 p-0.5">
        <label className="grid gap-1 text-xs text-muted">
          Database
          <select value={kind} onChange={(event) => (setKind(event.target.value as Kind), setTarget(''))} className={`${field} text-ink`}>
            <option value="sqlite">SQLite</option>
            <option value="postgres">PostgreSQL</option>
          </select>
        </label>
        <label className="grid gap-1 text-xs text-muted">
          {kind === 'sqlite' ? 'Path to the .db file' : 'Connection string'}
          <input
            type={kind === 'sqlite' ? 'text' : 'password'}
            value={target}
            onChange={(event) => setTarget(event.target.value)}
            required
            autoComplete="off"
            spellCheck={false}
            className={`${field} text-ink`}
          />
        </label>
        <button type="submit" disabled={busy} className="cta min-h-11 cursor-pointer rounded-lg border border-line bg-card px-4 font-semibold disabled:cursor-wait disabled:text-muted">
          {busy ? 'Connecting…' : 'Connect'}
        </button>
        <p className="text-xs text-muted">Read-only: the database is never changed. Choose a SQLite table to ask about it; it is read again for each question. PostgreSQL tables can only be browsed for now. Nothing about the connection is saved to disk.</p>
      </form>
      {error && <ErrorCard title="Couldn’t connect" message={error} />}
      {database && (
        <div className="mt-3" aria-live="polite">
          <p className="font-semibold break-all">{database.name}</p>
          <p className="text-xs text-muted">{database.tables.length === 1 ? '1 table' : `${database.tables.length} tables`}</p>
          {database.tables.map((table) => (
            <details key={table.name} className="border-b border-line py-1.5">
              <summary className="cursor-pointer font-medium break-all">{table.name}</summary>
              <ul className="mt-1 grid gap-1 text-xs">
                {table.columns.map((column) => (
                  <li key={column.name} className="flex justify-between gap-3">
                    <span className="[overflow-wrap:anywhere]">{column.name}</span>
                    <span className="text-muted">{column.type}</span>
                  </li>
                ))}
              </ul>
              {database.kind === 'sqlite' && (
                <button
                  type="button"
                  disabled={opening !== null}
                  onClick={() => open(database.target, table.name)}
                  className="cta mt-2 min-h-11 w-full cursor-pointer rounded-lg border border-line bg-card px-3 font-semibold disabled:cursor-wait disabled:text-muted"
                >
                  {opening === table.name ? 'Opening…' : 'Ask about this table'}
                </button>
              )}
              {openError?.table === table.name && <ErrorCard title={`Couldn’t open ${table.name}`} message={openError.message} />}
            </details>
          ))}
        </div>
      )}
    </details>
  )
}
