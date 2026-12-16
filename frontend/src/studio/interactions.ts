import type { DateRange, FilterValue, StudioState } from './types'

// The interaction rules. They are the same rules as backend/studio/state.py; both sides read
// tests/studio/interaction_contract.json, so they cannot drift apart without a test failing.

export type Action =
  | { type: 'click' | 'toggle'; tile: string; value: string }
  | { type: 'clear_tile'; tile: string }
  | { type: 'clear_all' }
  | { type: 'set_filter'; filter: string; value: FilterValue }
  | { type: 'remove_filter'; filter: string }
  | { type: 'set_grain'; grain: string }

const isRange = (value: FilterValue): value is DateRange => !Array.isArray(value)

export function apply(state: StudioState, action: Action): StudioState {
  const selections = Object.fromEntries(Object.entries(state.selections).map(([k, v]) => [k, [...v]]))
  const filters = { ...state.filters }
  let grain = state.grain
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
      return { filters: {}, selections: {}, grain }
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
  }
  return { filters, selections, grain }
}

// The state without its empty parts, as the contract writes it.
export function compact(state: StudioState): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  if (Object.keys(state.filters).length) out.filters = state.filters
  if (Object.keys(state.selections).length) out.selections = state.selections
  if (state.grain) out.grain = state.grain
  return out
}
