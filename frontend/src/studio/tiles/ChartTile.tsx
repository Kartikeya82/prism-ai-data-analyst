import { PlotFigure } from '../../components/ChartPanel'
import { figureFor } from '../chartFigures'
import type { TileResult } from '../types'
import TileFrame from './TileFrame'

// Every chart tile (bar, line and the Week 11 charts): the same frame, the same click-to-select where the
// chart has groups to pick from, a different figure. A chart with nothing to draw says why.
export default function ChartTile({ title, result, updating, onPick, onHover }: { title: string; result?: TileResult; updating?: boolean; onPick?: (label: string, additive: boolean) => void; onHover?: (label: string | null, at?: { x: number; y: number }) => void }) {
  const chart = result && result.status === 'done' ? figureFor(result) : null
  return (
    <TileFrame title={title} result={result} updating={updating}>
      {chart ? (
        <div role="img" aria-label={title} className="h-full min-h-48">
          <PlotFigure chart={chart} onPick={onPick} onHover={onHover} />
        </div>
      ) : (
        result?.note && <p className="text-sm text-[var(--muted)]">{result.note}</p>
      )}
      {chart &&
        result?.notes?.map((note) => (
          <p key={note} className="mt-1 text-xs text-[var(--muted)]">
            {note}
          </p>
        ))}
    </TileFrame>
  )
}
