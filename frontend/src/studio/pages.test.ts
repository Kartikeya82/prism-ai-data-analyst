import { describe, expect, it } from 'vitest'
import { chips } from './ChipRow'
import { apply, compact, prune } from './interactions'
import { detailPagesFor, filtersOn, pageView, withPageLayout } from './pages'
import { decodeState, encodeState } from './statelink'
import type { Spec, StudioState } from './types'

describe('pages', () => {
  const spec = {
    filters: [{ id: 'when', field: 'order_date', kind: 'date' }],
    dimensions: [{ id: 'by_region', field: 'region' }],
    pages: [
      { id: 'overview', kind: 'page' },
      { id: 'second', kind: 'page', filters: [{ id: 'second_region', field: 'region', kind: 'category' }] },
      { id: 'details', kind: 'detail', field: 'region' },
    ],
    layout: [
      { tile: 'a', x: 0, y: 0, w: 3, h: 2 },
      { tile: 'b', x: 0, y: 0, w: 3, h: 2 },
    ],
    tiles: [{ id: 'a', kind: 'bar', dimension: 'by_region', title: 'Revenue by region' }, { id: 'b', kind: 'kpi', page: 'second' }],
  } as unknown as Spec
  const drilled: StudioState = { filters: {}, selections: {}, page: 'details', drill: { tile: 'a', values: ['North'], from_page: 'overview' } }

  it('a page filter is a known filter, so a state keeps it', () => {
    const state: StudioState = { filters: { second_region: ['North'] }, selections: {} }
    expect(prune(state, spec)).toBe(state)
  })
  it('shows a page filter only on its own page', () => {
    const on = (page: string) => filtersOn(spec, page).map((f) => f.id)
    expect(on('overview')).toEqual(['when'])
    expect(on('second')).toEqual(['when', 'second_region'])
  })
  it('lists only the tiles of a page, with their places', () => {
    expect(pageView(spec, 'overview').tiles.map((t) => t.id)).toEqual(['a'])
    expect(pageView(spec, 'second').layout.map((p) => p.tile)).toEqual(['b'])
    expect(withPageLayout(spec, 'second', [{ tile: 'b', x: 4, y: 0, w: 3, h: 2 }]).map((p) => p.x)).toEqual([0, 4])
  })
  it('opens details only on the pages filtered to the column the tile groups', () => {
    expect(detailPagesFor(spec, spec.tiles[0]).map((p) => p.id)).toEqual(['details'])
    expect(detailPagesFor(spec, spec.tiles[1])).toEqual([])
  })
  it('a chip names the value a detail page is open on, and removing it goes back', () => {
    const made = chips(spec, drilled)
    expect(made.map((c) => c.text)).toEqual(['region: North'])
    expect(compact(apply(drilled, made[0].remove))).toEqual({ page: 'overview' })
  })
  it('a selection on another page is not a chip here', () => {
    const state: StudioState = { filters: {}, selections: { a: ['North'] }, page: 'second' }
    expect(chips(spec, state)).toEqual([])
  })
  it('prune drops a page that is gone and a value whose tile is gone, and keeps a live detail page', () => {
    expect(prune(drilled, spec)).toBe(drilled)
    expect(prune({ ...drilled, drill: { ...drilled.drill!, tile: 'gone' } }, spec).page).toBeUndefined()
    expect(prune({ filters: {}, selections: {}, page: 'removed' }, spec).page).toBeUndefined()
    expect(prune({ filters: {}, selections: {}, page: 'details' }, spec).page).toBeUndefined() // no value: no detail page
  })
  it('the address keeps the page and the value', () => {
    expect(decodeState(encodeState(drilled))).toEqual(drilled)
  })
})
