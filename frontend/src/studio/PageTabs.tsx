import { useState } from 'react'
import type { Action } from './interactions'
import { firstPage, kindOf, pagesOf, tabs } from './pages'
import type { Spec, StudioState } from './types'

// The pages of the dashboard as tabs, a Back button on a detail page, and (when editing) a small form to add a
// page. A detail or tooltip page is not a tab: a detail page opens from "Open details" on a value, a tooltip
// shows on hover; adding one here names the column whose value it shows.
export default function PageTabs({ spec, state, onAction, onAdd, readOnly }: { spec: Spec; state: StudioState; onAction: (a: Action) => void; onAdd?: (page: { id: string; title: string; kind: string; field?: string }) => void; readOnly?: boolean }) {
  const current = state.page ?? firstPage(spec)
  const shown = pagesOf(spec).find((p) => p.id === current)
  const [adding, setAdding] = useState(false)
  const [title, setTitle] = useState('')
  const [kind, setKind] = useState('page')
  const [field, setField] = useState('')
  const fields = [...new Set(spec.dimensions.filter((d) => !d.grain).map((d) => d.field))]
  const free = (base: string) => {
    const taken = new Set(pagesOf(spec).map((p) => p.id))
    const slug = base.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '') || 'page'
    let id = slug
    for (let n = 2; taken.has(id); n += 1) id = `${slug}_${n}`
    return id
  }
  const add = () => {
    if (!title.trim() || !onAdd || (kind !== 'page' && !field)) return
    onAdd({ id: free(title), title: title.trim(), kind, ...(kind !== 'page' ? { field } : {}) })
    setTitle('')
    setAdding(false)
  }
  const detail = shown && kindOf(shown) === 'detail'
  return (
    <nav aria-label="Pages" className="flex flex-wrap items-center gap-2 text-sm">
      {detail && (
        <button type="button" className="card px-3 py-1" onClick={() => onAction({ type: 'back' })}>
          ← Back
        </button>
      )}
      {detail ? (
        <span className="font-semibold">{shown?.title || shown?.id}</span>
      ) : (
        <div role="tablist" className="flex flex-wrap gap-1">
          {tabs(spec).map((p) => (
            <button key={p.id} type="button" role="tab" aria-selected={p.id === current} className={`px-3 py-1 ${p.id === current ? 'card font-semibold' : 'text-[var(--muted)] underline'}`} onClick={() => onAction({ type: 'open_page', page: p.id })}>
              {p.title || p.id}
            </button>
          ))}
        </div>
      )}
      {onAdd && !readOnly && !detail && (
        <>
          <button type="button" className="px-2 py-1 underline" aria-expanded={adding} onClick={() => setAdding(!adding)}>
            Add page
          </button>
          {adding && (
            <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); add() }}>
              <input aria-label="Page name" placeholder="Page name" value={title} onChange={(e) => setTitle(e.target.value)} />
              <select aria-label="Page kind" value={kind} onChange={(e) => setKind(e.target.value)}>
                <option value="page">Page</option>
                <option value="detail">Detail page (Open details)</option>
                <option value="tooltip">Tooltip page</option>
              </select>
              {kind !== 'page' && (
                <select aria-label="Column the page shows" value={field} onChange={(e) => setField(e.target.value)}>
                  <option value="">Column…</option>
                  {fields.map((f) => <option key={f} value={f}>{f}</option>)}
                </select>
              )}
              <button type="submit" className="card px-3 py-1" disabled={!title.trim() || (kind !== 'page' && !field)}>Add</button>
            </form>
          )}
        </>
      )}
    </nav>
  )
}
