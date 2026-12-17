import type { Action } from './interactions'
import { filtersOn, firstPage, pageOf } from './pages'
import type { DateRange, Spec, StudioState } from './types'

export type Chip = { key: string; text: string; remove: Action }

// Every active filter and selection on the page on show as a chip that removes itself, in the order the filter bar
// lists them. On a detail page the first chip is the value it was opened on; removing it goes back.
export function chips(spec: Spec, state: StudioState): Chip[] {
  const made: Chip[] = []
  const page = state.page ?? firstPage(spec)
  if (state.drill) {
    const source = spec.tiles.find((t) => t.id === state.drill!.tile)
    const field = spec.dimensions.find((d) => d.id === source?.dimension)?.field ?? source?.title ?? state.drill.tile
    made.push({ key: `d:${state.drill.tile}`, text: `${field}: ${state.drill.values.join(', ')}`, remove: { type: 'back' } })
  }
  // A detail page also shows what it carries over from the page it was opened on (that page's filters and the
  // selections on its other tiles), since they restrict its totals too.
  const from = state.drill?.from_page
  const shownFilters = [...filtersOn(spec, page), ...(from ? filtersOn(spec, from) : [])].filter((f, n, all) => all.findIndex((g) => g.id === f.id) === n)
  for (const f of shownFilters) {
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
    const carried = pageOf(spec, tile) === from && tile.id !== state.drill?.tile
    if (pageOf(spec, tile) !== page && !carried) continue // a click on one page filters that page only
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
