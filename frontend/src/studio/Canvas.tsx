import ChartTile from './tiles/ChartTile'
import KpiTile from './tiles/KpiTile'
import TableTile from './tiles/TableTile'
import type { Place, Spec, TileResult } from './types'

const ROW = 88 // px per grid row
const COLUMNS = 12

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

export default function Canvas({ spec, results, updating, onPick }: { spec: Spec; results: Record<string, TileResult>; updating: boolean; onPick: (tile: string, label: string) => void }) {
  const where = placements(spec)
  return (
    <div className="grid gap-3" style={{ gridTemplateColumns: `repeat(${COLUMNS}, minmax(0, 1fr))`, gridAutoRows: ROW }}>
      {spec.tiles.map((tile) => {
        const p = where[tile.id]
        const result = results[tile.id]
        const title = tile.title || tile.id
        const common = { title, result, updating }
        return (
          <div key={tile.id} style={{ gridColumn: `${p.x + 1} / span ${p.w}`, gridRow: `${p.y + 1} / span ${p.h}`, minWidth: 0 }}>
            {tile.kind === 'kpi' && <KpiTile {...common} />}
            {tile.kind === 'table' && <TableTile {...common} />}
            {(tile.kind === 'bar' || tile.kind === 'line') && <ChartTile {...common} onPick={(label) => onPick(tile.id, label)} />}
          </div>
        )
      })}
    </div>
  )
}
