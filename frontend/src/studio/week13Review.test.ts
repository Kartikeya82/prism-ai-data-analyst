import { describe, expect, it } from 'vitest'
import { prune } from './interactions'
import type { Spec, StudioState } from './types'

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
