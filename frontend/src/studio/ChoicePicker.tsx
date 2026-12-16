import { useEffect, useRef, useState } from 'react'
import type { Choices } from './types'

// A category filter: a button that drops down a searchable list of the values in the data. Ticking
// does nothing to the dashboard until Apply, so it does not rerun on every click.
export default function ChoicePicker({ field, picked, choices, onApply }: { field: string; picked: string[]; choices?: Choices; onApply: (next: string[]) => void }) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState<string[]>(picked)
  const [search, setSearch] = useState('')
  const box = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const away = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false)
    const escape = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', away)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('mousedown', away)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  const all = choices?.values ?? []
  const shown = all.filter((v) => v.toLowerCase().includes(search.trim().toLowerCase()))
  const toggle = (value: string) => setDraft(draft.includes(value) ? draft.filter((v) => v !== value) : [...draft, value])
  const apply = (next: string[]) => {
    onApply(next)
    setOpen(false)
  }
  const summary = picked.length === 0 ? 'All' : picked.length <= 2 ? picked.join(', ') : `${picked.length} chosen`

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        className="card flex items-center gap-2 px-3 py-2 text-sm"
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => {
          if (!open) {
            setDraft(picked)
            setSearch('')
          }
          setOpen(!open)
        }}
      >
        <span>{field}</span>
        <span className="max-w-48 truncate text-[var(--muted)]">{summary}</span>
        <span aria-hidden className="text-xs">▾</span>
      </button>
      {open && (
        <div role="dialog" aria-label={`${field} values`} className="card absolute top-full left-0 z-[2000] mt-2 w-72 p-3 shadow-lg">
          {!choices ? (
            <p className="text-sm text-[var(--muted)]">Loading…</p>
          ) : (
            <>
              {all.length > 8 && <input type="search" aria-label={`Search ${field}`} placeholder="Search" value={search} onChange={(e) => setSearch(e.target.value)} className="mb-2 w-full rounded-full border border-[var(--line)] bg-transparent px-3 py-1.5 text-sm" />}
              <div className="mb-1 flex items-center justify-between text-xs text-[var(--muted)]">
                <span>
                  {draft.length} of {all.length} chosen
                </span>
                <span className="flex gap-3">
                  <button type="button" className="hover:underline" onClick={() => setDraft([...new Set([...draft, ...shown])])}>
                    Select all
                  </button>
                  <button type="button" className="hover:underline" onClick={() => setDraft([])}>
                    None
                  </button>
                </span>
              </div>
              <div className="max-h-60 overflow-auto" role="group" aria-label={`${field} values`}>
                {shown.map((value) => {
                  const on = draft.includes(value)
                  return (
                    <label key={value} className={`flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-[var(--line)] ${on ? 'font-medium' : ''}`}>
                      <input type="checkbox" checked={on} onChange={() => toggle(value)} className="accent-[var(--accent)]" />
                      <span className="truncate">{value}</span>
                    </label>
                  )
                })}
                {shown.length === 0 && <p className="px-2 py-1.5 text-sm text-[var(--muted)]">Nothing matches “{search}”.</p>}
              </div>
              {choices.truncated && <p className="pt-2 text-xs text-[var(--muted)]">Only the first 500 values are listed; search narrows that list.</p>}
              <div className="mt-3 flex items-center gap-2">
                <button type="button" className="rounded-full px-3 py-2 text-sm text-[var(--muted)] hover:underline" onClick={() => apply([])}>
                  Clear
                </button>
                <button type="button" className="flex-1 rounded-full bg-[var(--accent)] px-4 py-2 text-sm font-semibold text-white" onClick={() => apply(draft)}>
                  Apply
                </button>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}
