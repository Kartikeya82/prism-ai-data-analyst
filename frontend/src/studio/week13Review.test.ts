import { describe, expect, it } from 'vitest'
import { chips } from './ChipRow'
import { prune } from './interactions'
import type { Spec, StudioState } from './types'

// A detail page's totals are restricted by what restricted the clicked tile: its page's own filters and the
// selections on the other tiles of its page. The chips on the detail page showed neither.
describe('chips on a detail page', () => {
  const spec = {
    filters: [{ id: 'when', field: 'order_date', kind: 'date' }],
    dimensions: [
      { id: 'by_region', field: 'region' },
      { id: 'by_status', field: 'status' },
    ],
    pages: [
      { id: 'overview', kind: 'page' },
      { id: 'second', kind: 'page', filters: [{ id: 'p_status', field: 'status', kind: 'category' }] },
      { id: 'details', kind: 'detail', field: 'region' },
    ],
    layout: [],
    tiles: [
      { id: 'a', kind: 'bar', dimension: 'by_region', title: 'By region', page: 'second' },
      { id: 'b', kind: 'bar', dimension: 'by_status', title: 'By status', page: 'second' },
      { id: 'c', kind: 'bar', dimension: 'by_status', title: 'Elsewhere' },
      { id: 'd', kind: 'bar', dimension: 'by_status', title: 'On the detail page', page: 'details' },
    ],
  } as unknown as Spec
  const state: StudioState = {
    filters: { p_status: ['done'], when: { start: '2026-01-01', end: '2026-03-31' } },
    selections: { a: ['North'], b: ['open'], c: ['shut'], d: ['late'] },
    page: 'details',
    drill: { tile: 'a', values: ['North'], from_page: 'second' },
  }

  it('show the value, then everything carried over from the page it was opened on, and its own', () => {
    expect(chips(spec, state).map((c) => c.text)).toEqual([
      'region: North',
      'order_date: 2026-01-01 to 2026-03-31',
      'status: done',
      'By status: open',
      'On the detail page: late',
    ])
  })
})

// Review of Studio Week 13. An edit that changes the tile a detail page was opened from (another column, or a
// kind with no groups to click) left the value in place; the backend then refused every run of the page.
describe('prune after an edit to the tile a detail page was opened from', () => {
  const spec = (tile: Record<string, unknown>) =>
    ({
      filters: [],
      dimensions: [
        { id: 'by_region', field: 'region' },
        { id: 'by_product', field: 'product' },
      ],
      pages: [
        { id: 'overview', kind: 'page' },
        { id: 'details', kind: 'detail', field: 'region' },
      ],
      layout: [],
      tiles: [{ id: 'a', kind: 'bar', dimension: 'by_region', ...tile }],
    }) as unknown as Spec
  const drilled: StudioState = { filters: {}, selections: {}, page: 'details', drill: { tile: 'a', values: ['North'], from_page: 'overview' } }

  it('keeps the value while the tile still groups the page column', () => {
    expect(prune(drilled, spec({}))).toBe(drilled)
  })
  it('drops it when the tile now groups another column', () => {
    const got = prune(drilled, spec({ dimension: 'by_product' }))
    expect(got.page).toBeUndefined()
    expect(got.drill).toBeUndefined()
  })
  it('drops it when the tile is now a number', () => {
    expect(prune(drilled, spec({ kind: 'kpi', dimension: undefined })).drill).toBeUndefined()
  })
})
