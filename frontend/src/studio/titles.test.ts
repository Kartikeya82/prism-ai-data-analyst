import { describe, expect, it } from 'vitest'
import { tileTitle } from './titles'
import type { Spec } from './types'

const spec = { filters: [], layout: [], tiles: [], dimensions: [{ id: 'by_month', field: 'order_date', grain: 'month' }, { id: 'by_category', field: 'category' }] } as Spec

describe('tileTitle', () => {
  it('follows the grain on a date tile', () => {
    expect(tileTitle({ id: 't', kind: 'line', dimension: 'by_month', title: 'Total revenue by month' }, spec, 'year')).toBe('Total revenue by year')
  })
  it('keeps the title with no grain chosen, on other tiles, and when it does not name one', () => {
    expect(tileTitle({ id: 't', kind: 'line', dimension: 'by_month', title: 'Total revenue by month' }, spec)).toBe('Total revenue by month')
    expect(tileTitle({ id: 'b', kind: 'bar', dimension: 'by_category', title: 'Revenue by month' }, spec, 'year')).toBe('Revenue by month')
    expect(tileTitle({ id: 't', kind: 'line', dimension: 'by_month', title: 'Revenue trend' }, spec, 'year')).toBe('Revenue trend')
  })
})
