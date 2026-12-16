import { describe, expect, it } from 'vitest'
import { monthCells, pick, rangeLabel, shiftMonth } from './calendar'

describe('calendar', () => {
  it('lays March 2025 out Monday first (it starts on a Saturday)', () => {
    const cells = monthCells(2025, 2)
    expect(cells.length % 7).toBe(0)
    expect(cells.slice(0, 5)).toEqual([null, null, null, null, null])
    expect(cells[5]).toBe('2025-03-01')
    expect(cells.filter(Boolean)).toHaveLength(31)
  })
  it('moves across years', () => {
    expect(shiftMonth(2025, 0, -1)).toEqual({ year: 2024, month: 11 })
    expect(shiftMonth(2025, 11, 1)).toEqual({ year: 2026, month: 0 })
  })
  it('starts a range, ends it, restarts on an earlier day, and starts afresh after a full range', () => {
    const one = pick({}, '2025-03-07')
    expect(one).toEqual({ start: '2025-03-07' })
    const two = pick(one, '2025-03-14')
    expect(two).toEqual({ start: '2025-03-07', end: '2025-03-14' })
    expect(pick(one, '2025-03-02')).toEqual({ start: '2025-03-02' })
    expect(pick(two, '2025-03-20')).toEqual({ start: '2025-03-20' })
  })
  it('words a range', () => {
    expect(rangeLabel({})).toBe('All dates')
    expect(rangeLabel({ start: '2025-03-07', end: '2025-03-14' })).toBe('7 Mar 2025 – 14 Mar 2025')
    expect(rangeLabel({ start: '2025-03-07' })).toBe('From 7 Mar 2025')
  })
})
