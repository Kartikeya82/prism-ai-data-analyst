import type { Action } from './interactions'
import type { Choices, DateRange, Spec, StudioState } from './types'

// One control per filter: a list of choices to tick for a category, a start and an end day for a date.
export default function FilterBar({ spec, state, choices, onAction }: { spec: Spec; state: StudioState; choices: Record<string, Choices>; onAction: (a: Action) => void }) {
  if (!spec.filters.length) return null
  return (
    <div className="flex flex-wrap items-start gap-3" role="group" aria-label="Filters">
      {spec.filters.map((f) => {
        const here = choices[f.id]
        if (f.kind === 'date') {
          const range = (state.filters[f.id] as DateRange | undefined) ?? {}
          const set = (next: DateRange) => onAction({ type: 'set_filter', filter: f.id, value: next })
          return (
            <fieldset key={f.id} className="card flex items-center gap-2 px-3 py-2 text-sm">
              <legend className="sr-only">{f.field}</legend>
              <span>{f.field}</span>
              <input type="date" aria-label={`${f.field} from`} value={range.start ?? ''} min={here?.min} max={range.end ?? here?.max} onChange={(e) => set({ ...range, start: e.target.value || undefined })} />
              <span aria-hidden>to</span>
              <input type="date" aria-label={`${f.field} to`} value={range.end ?? ''} min={range.start ?? here?.min} max={here?.max} onChange={(e) => set({ ...range, end: e.target.value || undefined })} />
            </fieldset>
          )
        }
        const picked = (state.filters[f.id] as string[] | undefined) ?? []
        const toggle = (value: string) => onAction({ type: 'set_filter', filter: f.id, value: picked.includes(value) ? picked.filter((v) => v !== value) : [...picked, value] })
        return (
          <details key={f.id} className="card relative px-3 py-2 text-sm">
            <summary className="cursor-pointer select-none">
              {f.field}
              {picked.length > 0 && <span className="ml-2 text-[var(--muted)]">{picked.length} chosen</span>}
            </summary>
            <div className="absolute z-10 mt-2 max-h-64 min-w-48 overflow-auto rounded border border-[var(--line)] bg-[var(--card)] p-2 shadow">
              {(here?.values ?? []).map((value) => (
                <label key={value} className="flex items-center gap-2 py-0.5">
                  <input type="checkbox" checked={picked.includes(value)} onChange={() => toggle(value)} />
                  {value}
                </label>
              ))}
              {here?.truncated && <p className="pt-1 text-xs text-[var(--muted)]">Only the first 500 choices are listed.</p>}
              {!here && <p className="text-xs text-[var(--muted)]">Loading…</p>}
            </div>
          </details>
        )
      })}
    </div>
  )
}
