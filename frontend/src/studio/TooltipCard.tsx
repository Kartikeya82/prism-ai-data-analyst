import type { Tooltip } from './types'

// The tooltip page's tiles for the value under the pointer, as a small card that follows it. Only the numbers the
// backend worked out are shown, already formatted; "Loading" until they arrive.
export default function TooltipCard({ label, at, data }: { label: string; at: { x: number; y: number }; data?: Tooltip }) {
  return (
    <aside role="tooltip" className="card pointer-events-none fixed z-50 grid max-w-xs gap-1 p-3 text-sm" style={{ left: at.x + 14, top: at.y + 14 }}>
      <p className="font-semibold">{data?.page.title || label}</p>
      {!data && <p className="text-[var(--muted)]">Loading…</p>}
      {data &&
        Object.values(data.tiles).map((tile) => (
          <div key={tile.tile_id}>
            <p className="text-xs text-[var(--muted)]">{tile.title || tile.tile_id}</p>
            {tile.status === 'failed' && <p>{tile.error}</p>}
            {tile.status === 'done' && tile.kind === 'kpi' && <p className="text-base font-semibold">{String(tile.display ?? 'n/a')}</p>}
            {tile.status === 'done' && tile.kind !== 'kpi' && (
              <ul>
                {(tile.rows ?? []).slice(0, 5).map((row, n) => (
                  <li key={String(row[0])}>
                    {String(row[0])}: {Array.isArray(tile.display) ? String(tile.display[n]) : String(row[1])}
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
    </aside>
  )
}
