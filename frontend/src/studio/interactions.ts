import { allFilters, detailPagesFor, pageOf, pagesOf } from './pages'

const SELECTABLE_KINDS = ['bar', 'line', 'stacked_bar', 'stacked_bar_100', 'area', 'stacked_area', 'combo', 'pie', 'donut'] // backend spec.SELECTABLE_KINDS
import type { DateRange, FilterValue, Spec, StudioState } from './types'

// The interaction rules. They are the same rules as backend/studio/state.py; both sides read
// tests/studio/interaction_contract.json, so they cannot drift apart without a test failing.

export type Action =
  | { type: 'click' | 'toggle'; tile: string; value: string }
  | { type: 'clear_tile'; tile: string }
  | { type: 'clear_all' }
  | { type: 'set_filter'; filter: string; value: FilterValue }
  | { type: 'remove_filter'; filter: string }
  | { type: 'set_grain'; grain: string }
  | { type: 'open_page'; page: string }
  | { type: 'drill'; tile: string; value: string; values?: string[]; page: string; from_page: string }
  | { type: 'back' }

const isRange = (value: FilterValue): value is DateRange => !Array.isArray(value)

export function apply(state: StudioState, action: Action): StudioState {
  const selections = Object.fromEntries(Object.entries(state.selections).map(([k, v]) => [k, [...v]]))
  const filters = { ...state.filters }
  let { grain, page, drill } = state
  switch (action.type) {
    case 'click': {
      const only = selections[action.tile]?.length === 1 && selections[action.tile][0] === action.value
      if (only) delete selections[action.tile]
      else selections[action.tile] = [action.value]
      break
    }
    case 'toggle': {
      const chosen = selections[action.tile] ?? []
      const next = chosen.includes(action.value) ? chosen.filter((v) => v !== action.value) : [...chosen, action.value]
      if (next.length) selections[action.tile] = next
      else delete selections[action.tile]
      break
    }
    case 'clear_tile':
      delete selections[action.tile]
      break
    case 'clear_all':
      return { filters: {}, selections: {}, grain, page, drill }
    case 'set_filter': {
      const empty = isRange(action.value) ? !action.value.start && !action.value.end : action.value.length === 0
      if (empty) delete filters[action.filter]
      else filters[action.filter] = action.value
      break
    }
    case 'remove_filter':
      delete filters[action.filter]
      break
    case 'set_grain':
      grain = action.grain
      break
    case 'open_page':
      page = action.page
      drill = undefined
      break
    case 'drill':
      page = action.page
      drill = { tile: action.tile, values: action.values ?? [action.value], from_page: action.from_page }
      break
    case 'back':
      page = drill?.from_page
      drill = undefined
      break
  }
  return { filters, selections, grain, page, drill }
}

// The state without its empty parts, as the contract writes it.
export function compact(state: StudioState): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  if (Object.keys(state.filters).length) out.filters = state.filters
  if (Object.keys(state.selections).length) out.selections = state.selections
  if (state.grain) out.grain = state.grain
  if (state.page) out.page = state.page
  if (state.drill) out.drill = state.drill
  return out
}

// After the dashboard changes (an edit, an undo), the view may name a filter or a tile that is no longer there,
// or a selection on a tile that is no longer a bar or a line. The backend refuses such a state, so it is dropped.
// Pages: the page on show, and a detail page's value, go with the page or the tile they belong to.
// An edit has to be run again when it changed what the tiles compute. Moving or resizing a tile
// changes only `layout`, so it does not.
export function needsRun(before: Spec, after: Spec): boolean {
  return JSON.stringify({ ...before, layout: null }) !== JSON.stringify({ ...after, layout: null })
}

export function prune(state: StudioState, spec: Spec): StudioState {
  const known = new Set(allFilters(spec).map((f) => f.id))
  const filters = Object.fromEntries(Object.entries(state.filters).filter(([id]) => known.has(id)))
  const clickable = new Set(spec.tiles.filter((t) => t.kind === 'bar' || t.kind === 'line').map((t) => t.id))
  const selections = Object.fromEntries(Object.entries(state.selections).filter(([id]) => clickable.has(id)))
  const shown = pagesOf(spec).find((p) => p.id === state.page)
  const source = state.drill && spec.tiles.find((t) => t.id === state.drill!.tile)
  // ...and only while the tile still has groups of the page's column to click (an edit may have changed it)
  const keepDrill = !!(shown && source && pageOf(spec, source) === state.drill!.from_page && SELECTABLE_KINDS.includes(source.kind) && detailPagesFor(spec, source).some((p) => p.id === shown.id))
  // A detail page cannot stay open without its value; a page that is gone sends the view to the first page.
  const page = shown && ((shown.kind ?? 'page') === 'page' || keepDrill) ? state.page : undefined
  const same =
    Object.keys(filters).length === Object.keys(state.filters).length &&
    Object.keys(selections).length === Object.keys(state.selections).length &&
    page === state.page &&
    keepDrill === !!state.drill
  if (same) return state
  const { drill, ...rest } = state
  return { ...rest, filters, selections, page, ...(keepDrill && page ? { drill } : {}) }
}
