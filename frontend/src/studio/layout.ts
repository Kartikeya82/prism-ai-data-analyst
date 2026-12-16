import type { Place } from './types'

// Moving and resizing tiles on the 12-column grid. Pure functions, so the rules can be tested.

export const COLUMNS = 12

export const overlaps = (a: Place, b: Place) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h

export type Cell = { w: number; h: number } // a grid cell in pixels, gap included

// A drag of (dx, dy) pixels as whole cells: it snaps to the nearest cell.
export const snap = (dx: number, dy: number, cell: Cell) => ({ cols: Math.round(dx / cell.w), rows: Math.round(dy / cell.h) })

// The place a tile would take after a move or a resize, kept inside the grid and at least one cell.
export function moved(place: Place, cols: number, rows: number): Place {
  return { ...place, x: Math.min(Math.max(0, place.x + cols), COLUMNS - place.w), y: Math.max(0, place.y + rows) }
}
export function resized(place: Place, cols: number, rows: number): Place {
  return { ...place, w: Math.min(Math.max(1, place.w + cols), COLUMNS - place.x), h: Math.max(1, place.h + rows) }
}

// The layout with `next` in place of the tile's old place, or null if it would overlap another tile.
export function relocate(layout: Place[], next: Place): Place[] | null {
  if (layout.some((p) => p.tile !== next.tile && overlaps(p, next))) return null
  return layout.map((p) => (p.tile === next.tile ? next : p))
}
