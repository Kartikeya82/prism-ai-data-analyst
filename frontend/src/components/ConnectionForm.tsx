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

  const open = async (from: Database, table: string) => {
    setOpening(table)
    setOpenError(null)
    try {
      onOpen(
        from.kind === 'sqlite'
          ? await postJson('/connections/sqlite/table', { path: from.target, table })
          : await postJson('/connections/postgres/table', { target: from.target, table }),
      )
    } catch (failure) {
      setOpenError({ table, message: (failure as Error).message })
    } finally {
      setOpening(null)
    }
  }

  const sqlite = kind === 'sqlite'
  const kinds: { id: Kind; name: string; note: string }[] = [
    { id: 'sqlite', name: 'SQLite', note: 'A .db file. Ask questions about a table.' },
    { id: 'postgres', name: 'PostgreSQL', note: 'A server. Ask about a 500-row sample of a table.' },
  ]

  return (
    <section aria-labelledby="connect-heading" className="card p-5 text-left text-sm">
      <h3 id="connect-heading" className="text-lg font-semibold">
        Connect a database
      </h3>
      <p className="mt-1 text-muted">Read-only: it is never changed. A connection string is never saved.</p>

      <form onSubmit={connect} className="mt-4 grid gap-3">
        <div role="radiogroup" aria-label="Kind of database" className="grid grid-cols-2 gap-2">
          {kinds.map((option) => (
            <label key={option.id} className={`cursor-pointer rounded-lg border p-3 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent ${kind === option.id ? 'border-accent bg-soft' : 'border-line hover:border-muted'}`}>
              <input type="radio" name="kind" value={option.id} checked={kind === option.id} onChange={() => (setKind(option.id), setTarget(''), setError(null), setDatabase(null))} className="sr-only" />
              <span className="block font-semibold">{option.name}</span>
              <span className="mt-0.5 block text-xs text-muted">{option.note}</span>
            </label>
          ))}
        </div>
        <label className="grid gap-1.5">
          <span className="font-semibold">{sqlite ? 'Path to the .db file' : 'Connection string'}</span>
          <input
            type={sqlite ? 'text' : 'password'}
            value={target}
            onChange={(event) => setTarget(event.target.value)}
            placeholder={sqlite ? String.raw`C:\data\shop.db` : 'postgresql://user:password@host:5432/name'}
            required
            autoComplete="off"
            spellCheck={false}
            className={`${field} font-mono text-[0.8125rem] text-ink placeholder:text-muted`}
          />
          <span className="text-xs text-muted">{sqlite ? 'The full path on this computer. The file stays where it is.' : 'Hidden as you type. Opening a table saves a sample of its rows on this computer.'}</span>
        </label>
        <button type="submit" disabled={busy || !target.trim()} className="min-h-11 cursor-pointer rounded-lg bg-accent px-4 font-bold text-on-accent disabled:cursor-not-allowed disabled:opacity-60">
          {busy ? 'Connecting…' : 'Connect'}
        </button>
      </form>

      {error && <ErrorCard title="Couldn’t connect" message={error} />}
      {database && (
        <div className="mt-5 border-t border-line pt-4" aria-live="polite">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-semibold break-all">{database.name}</p>
            <span className="rounded-md bg-pass-soft px-2.5 py-1 text-xs font-bold text-pass">Connected, {database.tables.length === 1 ? '1 table' : `${database.tables.length} tables`}</span>
          </div>
          <ul className="mt-3 grid gap-2">
            {database.tables.map((table) => (
              <li key={table.name} className="rounded-lg border border-line bg-soft p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="min-w-0">
                    <p className="font-semibold break-all">{table.name}</p>
                    <p className="text-xs text-muted">{table.columns.length === 1 ? '1 column' : `${table.columns.length} columns`}</p>
                  </div>
                  <button type="button" disabled={opening !== null} onClick={() => open(database, table.name)} className="cta min-h-11 shrink-0 cursor-pointer rounded-lg border border-line bg-card px-4 font-semibold disabled:cursor-wait disabled:text-muted">
                    {opening === table.name ? 'Opening…' : database.kind === 'sqlite' ? 'Ask about this table' : 'Ask about a sample'}
                  </button>
                </div>
                <details className="mt-2">
                  <summary className="cursor-pointer text-xs font-semibold text-muted hover:text-ink">Show columns</summary>
                  <ul className="mt-2 grid gap-1 text-xs">
                    {table.columns.map((column) => (
                      <li key={column.name} className="flex justify-between gap-3">
                        <span className="[overflow-wrap:anywhere]">{column.name}</span>
                        <span className="text-muted">{column.type}</span>
                      </li>
                    ))}
                  </ul>
                </details>
                {openError?.table === table.name && <ErrorCard title={`Couldn’t open ${table.name}`} message={openError.message} />}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
