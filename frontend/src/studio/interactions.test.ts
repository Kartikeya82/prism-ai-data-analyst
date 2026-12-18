import { describe, expect, it } from 'vitest'
import contract from '../../../tests/studio/interaction_contract.json'
import { chips } from './ChipRow'
import { type Action, apply, compact, needsRun, prune } from './interactions'
import { COLUMNS, moved, overlaps, relocate, resized, snap } from './layout'
import { decodeState, encodeState } from './statelink'
import type { Place, Spec, StudioState } from './types'

// The contract file is shared with the backend's tests (tests/studio/test_studio_interactions.py).

const asState = (raw: Record<string, unknown>): StudioState => ({ filters: {}, selections: {}, ...raw }) as StudioState

describe('the interaction contract', () => {
  for (const c of contract.cases as { name: string; start: Record<string, unknown>; action: Action; expect: Record<string, unknown> }[]) {
    it(c.name, () => {
      const start = asState(c.start)
      const before = structuredClone(start)
      expect(compact(apply(start, c.action))).toEqual(c.expect)
      expect(start).toEqual(before) // not changed in place
    })
  }
})

describe('chips', () => {
  const spec: Spec = {
    filters: [{ id: 'region', field: 'region', kind: 'category' }, { id: 'when', field: 'order_date', kind: 'date' }],
    dimensions: [],
    tiles: [{ id: 'regions', kind: 'bar', title: 'Revenue by region' }],
    layout: [],
  }
  it('lists every active filter and selection, each able to remove itself', () => {
    const state: StudioState = { filters: { region: ['North', 'West'], when: { start: '2026-02-01' } }, selections: { regions: ['North'] } }
    const made = chips(spec, state)
    expect(made.map((c) => c.text)).toEqual(['region: North, West', 'order_date: from 2026-02-01', 'Revenue by region: North'])
    expect(compact(apply(state, made[2].remove))).toEqual({ filters: state.filters })
    expect(compact(apply(state, made[0].remove)).filters).toEqual({ when: { start: '2026-02-01' } })
  })
  it('lists nothing when nothing is chosen', () => expect(chips(spec, { filters: {}, selections: {} })).toEqual([]))
})

describe('layout', () => {
  const a: Place = { tile: 'a', x: 0, y: 0, w: 4, h: 2 }
  const b: Place = { tile: 'b', x: 4, y: 0, w: 4, h: 2 }
  it('snaps a drag to whole cells', () => expect(snap(130, -40, { w: 100, h: 100 })).toEqual({ cols: 1, rows: -0 }))
  it('keeps a moved tile inside the grid', () => {
    expect(moved(a, -3, -3)).toMatchObject({ x: 0, y: 0 })
    expect(moved(b, 99, 0).x).toBe(COLUMNS - b.w)
  })
  it('keeps a resized tile at least one cell and inside the grid', () => {
    expect(resized(a, -9, -9)).toMatchObject({ w: 1, h: 1 })
    expect(resized(b, 99, 0).w).toBe(COLUMNS - b.x)
  })
  it('refuses a place that overlaps another tile, and accepts one that does not', () => {
    expect(overlaps(a, { ...b, x: 3 })).toBe(true)
    expect(relocate([a, b], { ...a, w: 5 })).toBeNull()
    expect(relocate([a, b], { ...a, y: 2 })).toEqual([{ ...a, y: 2 }, b])
  })
})

describe('the state in the address bar', () => {
  it('round-trips, including non-ASCII values', () => {
    const state: StudioState = { filters: { region: ['Zürich', "O'Brien"], when: { start: '2026-02-01', end: '2026-02-28' } }, selections: { regions: ['North'] }, grain: 'month' }
    expect(decodeState(encodeState(state))).toEqual(state)
  })
  it('reads nothing sensible from garbage', () => {
    expect(decodeState('%%%')).toBeNull()
    expect(decodeState(btoa('[1,2]'))).toBeNull()
  })
})

describe('prune', () => {
  const spec = { filters: [{ id: 'when', field: 'order_date', kind: 'date' }], dimensions: [], layout: [], tiles: [{ id: 'bars', kind: 'bar' }, { id: 'grid', kind: 'table' }] } as unknown as Spec
  it('drops a filter that no longer exists and a selection on a tile that is no longer a bar or a line', () => {
    const state: StudioState = { filters: { status: ['cancelled'], when: { start: '2026-01-01' } }, selections: { bars: ['North'], grid: ['x'], gone: ['y'] } }
    expect(prune(state, spec)).toEqual({ filters: { when: { start: '2026-01-01' } }, selections: { bars: ['North'] } })
  })
  it('returns the same state when nothing is stale', () => {
    const state: StudioState = { filters: { when: {} }, selections: { bars: ['North'] } }
    expect(prune(state, spec)).toBe(state)
  })
})

describe('needsRun', () => {
  const spec = { tiles: [{ id: 'a' }], measures: [{ id: 'total' }], layout: [{ tile: 'a', x: 0, y: 0, w: 4, h: 3 }] } as unknown as Spec
  it('is false when only the layout changed', () => {
    expect(needsRun(spec, { ...spec, layout: [{ tile: 'a', x: 2, y: 1, w: 6, h: 4 }] } as unknown as Spec)).toBe(false)
  })
  it('is true when a tile is added or a measure changes', () => {
    expect(needsRun(spec, { ...spec, tiles: [...spec.tiles, { id: 'b' }] } as unknown as Spec)).toBe(true)
    expect(needsRun(spec, { ...spec, measures: [{ id: 'total', op: 'average' }] } as unknown as Spec)).toBe(true)
  })
})
