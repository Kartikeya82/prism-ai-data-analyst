import { useRef, useState } from 'react'
import { COLUMNS, moved, relocate, resized, snap } from './layout'
import { detailPagesFor } from './pages'
import ChartTile from './tiles/ChartTile'
import KpiTile from './tiles/KpiTile'
import MatrixTile from './tiles/MatrixTile'
import TableTile from './tiles/TableTile'
import { tileTitle } from './titles'
import type { Place, Spec, TileResult } from './types'

const ROW = 88 // px per grid row
// The charts a click selects on (the value on the category axis, or the slice); the server's SELECTABLE_KINDS.
const SELECTABLE = ['bar', 'line', 'stacked_bar', 'stacked_bar_100', 'area', 'stacked_area', 'combo', 'pie', 'donut']
const GAP = 12

// Tiles the layout does not place go underneath, half a row wide each, so none is lost.
export function placements(spec: Spec): Record<string, Place> {
  const placed = Object.fromEntries(spec.layout.map((p) => [p.tile, p]))
  let bottom = Math.max(0, ...spec.layout.map((p) => p.y + p.h))
  for (const tile of spec.tiles) {
    if (placed[tile.id]) continue
    placed[tile.id] = { tile: tile.id, x: 0, y: bottom, w: 6, h: 3 }
    bottom += 3
  }
  return placed
}

type Drag = { tile: string; mode: 'move' | 'resize'; x: number; y: number; cols: number; rows: number }

// Pages (Week 13): `spec` is one page's view (pageView). A tile with a value picked and a detail page for its column
// offers "Open details"; a tile with a tooltip page reports the value under the pointer.
type Pages = { selections: Record<string, string[]>; onDrill: (tile: string, values: string[], page: string) => void; onHover: (tile: string, label: string | null, at?: { x: number; y: number }) => void }

export default function Canvas({ spec, grain, results, updating, onPick, onLayout, pages }: { spec: Spec; grain?: string; results: Record<string, TileResult>; updating: (tile: string) => boolean; onPick: (tile: string, label: string, additive: boolean) => void; onLayout?: (layout: Place[]) => void; pages?: Pages }) {
  const where = placements(spec)
  const box = useRef<HTMLDivElement>(null)
  const [drag, setDrag] = useState<Drag | null>(null)

  // The place the dragged tile would take, or null where it would overlap or nothing is being dragged.
  const layout = Object.values(where)
  const proposed = (d: Drag) => (d.mode === 'move' ? moved(where[d.tile], d.cols, d.rows) : resized(where[d.tile], d.cols, d.rows))
  const free = drag && relocate(layout, proposed(drag))

  const begin = (tile: string, mode: Drag['mode']) => (event: React.PointerEvent) => {
    if (!onLayout || event.button !== 0) return
    event.preventDefault()
    const width = box.current!.getBoundingClientRect().width
    const cell = { w: (width + GAP) / COLUMNS, h: ROW + GAP }
    const start = { x: event.clientX, y: event.clientY }
    let last: Drag = { tile, mode, ...start, cols: 0, rows: 0 }
    setDrag(last)
    const move = (e: PointerEvent) => {
      const { cols, rows } = snap(e.clientX - start.x, e.clientY - start.y, cell)
      last = { ...last, cols, rows }
      setDrag(last)
    }
    const finish = () => {
      removeEventListener('pointermove', move)
      removeEventListener('pointerup', finish)
      setDrag(null)
      const next = relocate(layout, last.mode === 'move' ? moved(where[tile], last.cols, last.rows) : resized(where[tile], last.cols, last.rows))
      if (next && (last.cols || last.rows)) onLayout(next) // saved on release
    }
    addEventListener('pointermove', move)
    addEventListener('pointerup', finish)
  }

  const at = (p: Place) => ({ gridColumn: `${p.x + 1} / span ${p.w}`, gridRow: `${p.y + 1} / span ${p.h}` })
  if (spec.tiles.length === 0) return <p className="text-sm text-[var(--muted)]">This page has no tiles yet. Ask for one above, for example: show total by month.</p>
  return (
    <div ref={box} className="relative grid" style={{ gap: GAP, gridTemplateColumns: `repeat(${COLUMNS}, minmax(0, 1fr))`, gridAutoRows: ROW }}>
      {spec.tiles.map((tile) => {
        const p = where[tile.id]
        // A result left over from before the tile changed type (a line made a table) is not this tile's.
        const result = results[tile.id]?.kind === tile.kind ? results[tile.id] : undefined
        const common = { title: tileTitle(tile, spec, grain), result, updating: updating(tile.id) }
        return (
          <div key={tile.id} className="group relative min-w-0" style={at(p)}>
            {tile.kind === 'kpi' && <KpiTile {...common} />}
            {tile.kind === 'table' && <TableTile {...common} />}
            {tile.kind === 'matrix' && <MatrixTile {...common} />}
            {tile.kind !== 'kpi' && tile.kind !== 'table' && tile.kind !== 'matrix' && <ChartTile {...common} onPick={SELECTABLE.includes(tile.kind) ? (label, additive) => onPick(tile.id, label, additive) : undefined} onHover={pages && tile.tooltip ? (label, at) => pages.onHover(tile.id, label, at) : undefined} />}
            {pages && (pages.selections[tile.id]?.length ?? 0) > 0 &&
              detailPagesFor(spec, tile).map((page) => (
                <button key={page.id} type="button" className="card absolute bottom-1 left-1 px-2 py-0.5 text-xs" onClick={() => pages.onDrill(tile.id, pages.selections[tile.id], page.id)}>
                  Open details{detailPagesFor(spec, tile).length > 1 ? `: ${page.title || page.id}` : ''}
                </button>
              ))}
            {onLayout && (
              <>
                <button type="button" aria-label={`Move ${common.title}`} title="Drag to move" onPointerDown={begin(tile.id, 'move')} className="absolute top-1 right-1 cursor-grab rounded px-1 text-xs text-[var(--muted)] opacity-0 group-hover:opacity-100 focus-visible:opacity-100" style={{ touchAction: 'none' }}>
                  ⠿
                </button>
                <button type="button" aria-label={`Resize ${common.title}`} title="Drag to resize" onPointerDown={begin(tile.id, 'resize')} className="absolute right-0 bottom-0 h-4 w-4 cursor-nwse-resize opacity-0 group-hover:opacity-100 focus-visible:opacity-100" style={{ touchAction: 'none', borderRight: '3px solid var(--muted)', borderBottom: '3px solid var(--muted)' }} />
              </>
            )}
          </div>
        )
      })}
      {drag && (
        <div aria-hidden className="pointer-events-none rounded" style={{ ...at(proposed(drag)), border: `2px dashed ${free ? 'var(--accent)' : 'var(--muted)'}`, opacity: free ? 1 : 0.4 }} />
      )}
    </div>
  )
}
