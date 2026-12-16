// Calendar arithmetic for the date-range picker. Days are ISO strings (YYYY-MM-DD) and every
// calculation is in UTC, so the browser's time zone never moves a day.

export const WEEKDAYS = ['M', 'T', 'W', 'T', 'F', 'S', 'S']

export function iso(year: number, month: number, day: number): string {
  return `${String(year).padStart(4, '0')}-${String(month + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`
}

// The cells of one month, Monday first: a day's ISO string, or null for padding before and after.
export function monthCells(year: number, month: number): (string | null)[] {
  const days = new Date(Date.UTC(year, month + 1, 0)).getUTCDate()
  const lead = (new Date(Date.UTC(year, month, 1)).getUTCDay() + 6) % 7
  const cells: (string | null)[] = Array(lead).fill(null)
  for (let d = 1; d <= days; d++) cells.push(iso(year, month, d))
  while (cells.length % 7) cells.push(null)
  return cells
}

export function shiftMonth(year: number, month: number, by: number): { year: number; month: number } {
  const t = year * 12 + month + by
  return { year: Math.floor(t / 12), month: ((t % 12) + 12) % 12 }
}

// A click on a day: the first click starts a range, the second ends it (an earlier day restarts it),
// and a click after a complete range starts a new one.
export function pick(range: { start?: string; end?: string }, day: string): { start?: string; end?: string } {
  if (!range.start || range.end) return { start: day }
  return day < range.start ? { start: day } : { start: range.start, end: day }
}

export function dayLabel(day: string): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
}

export function rangeLabel(range: { start?: string; end?: string }): string {
  if (range.start && range.end) return `${dayLabel(range.start)} – ${dayLabel(range.end)}`
  if (range.start) return `From ${dayLabel(range.start)}`
  if (range.end) return `Until ${dayLabel(range.end)}`
  return 'All dates'
}
