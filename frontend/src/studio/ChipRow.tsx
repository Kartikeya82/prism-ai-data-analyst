import type { Action } from './interactions'
import type { DateRange, Spec, StudioState } from './types'

export type Chip = { key: string; text: string; remove: Action }

// Every active filter and selection as a chip that removes itself, in the order the filter bar lists them.
export function chips(spec: Spec, state: StudioState): Chip[] {
  const made: Chip[] = []
  for (const f of spec.filters) {
    const value = state.filters[f.id]
    if (!value) continue
    if (Array.isArray(value)) {
      if (value.length) made.push({ key: `f:${f.id}`, text: `${f.field}: ${value.join(', ')}`, remove: { type: 'remove_filter', filter: f.id } })
    } else if ((value as DateRange).start || (value as DateRange).end) {
      const { start, end } = value as DateRange
      const span = start && end ? `${start} to ${end}` : start ? `from ${start}` : `until ${end}`
      made.push({ key: `f:${f.id}`, text: `${f.field}: ${span}`, remove: { type: 'remove_filter', filter: f.id } })
    }
  }
  for (const tile of spec.tiles) {
    for (const value of state.selections[tile.id] ?? []) {
      made.push({ key: `s:${tile.id}:${value}`, text: `${tile.title || tile.id}: ${value}`, remove: { type: 'toggle', tile: tile.id, value } })
    }
  }
  return made
}

export default function ChipRow({ spec, state, onAction }: { spec: Spec; state: StudioState; onAction: (a: Action) => void }) {
  const active = chips(spec, state)
  if (!active.length) return null
  return (
    <ul className="flex flex-wrap items-center gap-2" aria-label="Active filters">
      {active.map((chip) => (
        <li key={chip.key}>
          <button type="button" className="card flex items-center gap-2 px-3 py-1 text-sm" aria-label={`Remove ${chip.text}`} onClick={() => onAction(chip.remove)}>
            {chip.text} <span aria-hidden>×</span>
          </button>
        </li>
      ))}
      <li>
        <button type="button" className="px-2 py-1 text-sm underline" onClick={() => onAction({ type: 'clear_all' })}>
          Clear all
        </button>
      </li>
    </ul>
  )
}
