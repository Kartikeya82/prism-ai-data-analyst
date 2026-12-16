import { useState } from 'react'
import type { Dashboard } from './types'

// The three things that can stop a dashboard being edited or trusted: another window holds the edit
// lock, the data has a newer version, or the data no longer has a field the dashboard uses.

export function LockNotice({ onTakeOver }: { onTakeOver: () => void }) {
  return (
    <p role="status" className="card flex flex-wrap items-center gap-3 p-3 text-sm">
      This dashboard is open for editing in another window, so this one is read-only.
      <button type="button" className="card px-3 py-1" onClick={onTakeOver}>Take over editing</button>
    </p>
  )
}

// Spark did not answer (or the dashboard has a tile Spark cannot run): the person chooses, nothing
// switches by itself.
export function EngineNotice({ failed, message, onRetry, onSwitch }: { failed: number; message: string; onRetry: () => void; onSwitch: () => void }) {
  return (
    <p role="alert" className="card flex flex-wrap items-center gap-3 p-3 text-sm">
      {message || `Spark did not answer for ${failed} ${failed === 1 ? 'tile' : 'tiles'}.`}
      <button type="button" className="card px-3 py-1" onClick={onRetry}>Retry</button>
      <button type="button" className="card px-3 py-1" onClick={onSwitch}>Switch dashboard to DuckDB</button>
    </p>
  )
}

export function NewerNotice({ deleted, onUpdate }: { deleted: boolean; onUpdate: () => void }) {
  if (deleted) return <p role="alert" className="card p-3 text-sm">This dataset has been deleted. The dashboard stays as it is, but it cannot be run.</p>
  return (
    <p role="status" className="card flex flex-wrap items-center gap-3 p-3 text-sm">
      A newer version of this data exists.
      <button type="button" className="card px-3 py-1" onClick={onUpdate}>Use the newer version</button>
    </p>
  )
}

// Each field the dashboard uses that the data no longer has can be pointed at one of the new fields.
export function RemapPanel({ dashboard, disabled, onApply }: { dashboard: Dashboard; disabled: boolean; onApply: (mapping: Record<string, string>) => void }) {
  const { missing, retyped, added } = dashboard.compatibility
  const gone = [...missing, ...retyped]
  const [chosen, setChosen] = useState<Record<string, string>>({})
  const mapping = Object.fromEntries(Object.entries(chosen).filter(([, to]) => to))
  return (
    <section className="card grid gap-2 p-3 text-sm" aria-label="Fields to map">
      <p role="alert">The data no longer has what this dashboard uses ({gone.join(', ')}). Pick the field that replaces each one.</p>
      {gone.map((name) => (
        <label key={name} className="flex flex-wrap items-center gap-2">
          <span className="min-w-32">{name}</span>
          <select value={chosen[name] ?? ''} onChange={(e) => setChosen({ ...chosen, [name]: e.target.value })}>
            <option value="">Choose a field…</option>
            {added.map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        </label>
      ))}
      <button type="button" className="card w-fit px-3 py-1" disabled={disabled || Object.keys(mapping).length < gone.length} onClick={() => onApply(mapping)}>Apply mapping</button>
    </section>
  )
}
