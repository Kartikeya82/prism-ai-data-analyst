import { useEffect, useRef, useState } from 'react'
import { WEEKDAYS, monthCells, pick, rangeLabel, shiftMonth } from './calendar'
import type { DateRange } from './types'

// A date range chosen on a calendar that drops down from a button. Nothing changes the dashboard until
// Apply, so a range is never half-set while the person is still clicking.
export default function DateRangePicker({ field, value, min, max, onApply }: { field: string; value: DateRange; min?: string; max?: string; onApply: (next: DateRange) => void }) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState<DateRange>(value)
  const [view, setView] = useState(() => start(value, max))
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

  const toggle = () => {
    if (!open) {
      setDraft(value)
      setView(start(value, max))
    }
    setOpen(!open)
  }
  const apply = (next: DateRange) => {
    onApply(next)
    setOpen(false)
  }
  const title = new Date(Date.UTC(view.year, view.month, 1)).toLocaleDateString('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' })
  const to = draft.end ?? draft.start

  return (
    <div ref={box} className="relative">
      <button type="button" className="card flex items-center gap-2 px-3 py-2 text-sm" aria-haspopup="dialog" aria-expanded={open} onClick={toggle}>
        <span>{field}</span>
        <span className="text-[var(--muted)]">{rangeLabel(value)}</span>
        <span aria-hidden className="text-xs">▾</span>
      </button>
      {open && (
        <div role="dialog" aria-label={`${field} range`} className="card absolute top-full left-0 z-[2000] mt-2 w-72 p-3 shadow-lg">
          <div className="mb-2 flex items-center justify-between">
            <button type="button" aria-label="Previous month" className="h-8 w-8 rounded-full hover:bg-[var(--line)]" onClick={() => setView(shiftMonth(view.year, view.month, -1))}>
              ‹
            </button>
            <p className="text-sm font-semibold" aria-live="polite">
              {title}
            </p>
            <button type="button" aria-label="Next month" className="h-8 w-8 rounded-full hover:bg-[var(--line)]" onClick={() => setView(shiftMonth(view.year, view.month, 1))}>
              ›
            </button>
          </div>
          <div className="grid grid-cols-7 text-center text-xs text-[var(--muted)]" aria-hidden>
            {WEEKDAYS.map((d, i) => (
              <span key={i} className="py-1">
                {d}
              </span>
            ))}
          </div>
          <div className="grid grid-cols-7">
            {monthCells(view.year, view.month).map((day, i) => {
              if (!day) return <span key={i} />
              const edge = day === draft.start || day === draft.end || (!draft.end && day === draft.start)
              const inside = !!draft.start && !!to && day > draft.start && day < to
              const blocked = (!!min && day < min) || (!!max && day > max)
              return (
                <button
                  key={day}
                  type="button"
                  disabled={blocked}
                  aria-pressed={edge}
                  aria-label={day}
                  onClick={() => setDraft(pick(draft, day))}
                  className={`h-9 text-sm tabular-nums disabled:opacity-30 ${edge ? 'rounded-full bg-[var(--accent)] font-semibold text-white' : inside ? 'bg-[color-mix(in_srgb,var(--accent)_16%,transparent)]' : 'rounded-full hover:bg-[var(--line)]'}`}
                >
                  {Number(day.slice(8))}
                </button>
              )
            })}
          </div>
          <div className="mt-3 flex items-center gap-2">
            <button type="button" className="rounded-full px-3 py-2 text-sm text-[var(--muted)] hover:underline" onClick={() => apply({})}>
              Clear
            </button>
            <button type="button" className="flex-1 rounded-full bg-[var(--accent)] px-4 py-2 text-sm font-semibold text-white" onClick={() => apply(draft)}>
              Apply
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

// The calendar opens on the range's start, else on the latest day the data has, else today.
function start(range: DateRange, max?: string) {
  const day = range.start ?? range.end ?? max
  const d = day ? new Date(`${day}T00:00:00Z`) : new Date()
  return { year: d.getUTCFullYear(), month: d.getUTCMonth() }
}
