import { useState } from 'react'
import { postJson } from '../api'
import type { HierarchyCheck, Spec } from './types'

// Declaring a hierarchy, kept minimal: pick the broader and the finer column, ask the backend to check that every
// finer value belongs to exactly one broader value, and add it only if it does. When it does not, the finer values
// that break it are listed with their parents.
export default function HierarchyPanel({ datasetId, spec, disabled, onAdd }: { datasetId: string; spec: Spec; disabled?: boolean; onAdd: (levels: string[]) => void }) {
  const [parent, setParent] = useState('')
  const [child, setChild] = useState('')
  const [got, setGot] = useState<HierarchyCheck | null>(null)
  const [message, setMessage] = useState('')
  const columns = [...new Set([...spec.dimensions.filter((d) => !d.grain).map((d) => d.field), ...(spec.hierarchies ?? []).flatMap((h) => h.levels)])]
  const check = async () => {
    setMessage('')
    setGot(null)
    try {
      setGot(await postJson('/api/studio/hierarchies/check', { dataset_id: datasetId, levels: [parent, child] }))
    } catch (e) {
      setMessage((e as Error).message)
    }
  }
  return (
    <details className="text-sm">
      <summary className="cursor-pointer">Hierarchies{spec.hierarchies?.length ? ` (${spec.hierarchies.map((h) => h.levels.join(' → ')).join('; ')})` : ''}</summary>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <select aria-label="Broader column" value={parent} onChange={(e) => { setParent(e.target.value); setGot(null) }}>
          <option value="">Broader column…</option>
          {columns.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <span aria-hidden>→</span>
        <select aria-label="Finer column" value={child} onChange={(e) => { setChild(e.target.value); setGot(null) }}>
          <option value="">Finer column…</option>
          {columns.filter((c) => c !== parent).map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <button type="button" className="card px-3 py-1" disabled={!parent || !child} onClick={() => void check()}>Check</button>
        {got?.ok && <button type="button" className="card px-3 py-1" disabled={disabled} onClick={() => onAdd(got.levels)}>Add hierarchy</button>}
      </div>
      {message && <p role="alert">{message}</p>}
      {got?.ok && <p role="status">Every {child} belongs to exactly one {parent}.</p>}
      {got && !got.ok && (
        <div role="alert" className="mt-2">
          <p>{got.reasons[0]}</p>
          <ul className="list-disc pl-5">
            {got.pairs.flatMap((p) => p.breaking).map((b) => <li key={b.child}>{b.child}: {b.parents.join(', ')}</li>)}
          </ul>
        </div>
      )}
    </details>
  )
}
