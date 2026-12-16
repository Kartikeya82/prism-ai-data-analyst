import type { TileResult } from '../types'
import TileFrame from './TileFrame'

export default function KpiTile({ title, result, updating }: { title: string; result?: TileResult; updating?: boolean }) {
  return (
    <TileFrame title={title} result={result} updating={updating}>
      <p className="text-4xl font-semibold tabular-nums">{result?.display as string}</p>
      {result?.note && <p className="mt-1 text-xs text-[var(--muted)]">{result.note}</p>}
    </TileFrame>
  )
}
