import { PlotFigure } from '../../components/ChartPanel'
import { barFigure, lineFigure } from '../figures'
import type { TileResult } from '../types'
import TileFrame from './TileFrame'

// The bar and the line tile: the same frame, the same click-to-select, a different figure.
export default function ChartTile({ title, result, updating, onPick }: { title: string; result?: TileResult; updating?: boolean; onPick?: (label: string, additive: boolean) => void }) {
  const chart = result && result.status === 'done' ? (result.kind === 'line' ? lineFigure(result) : barFigure(result)) : null
  return (
    <TileFrame title={title} result={result} updating={updating}>
      {chart && (
        <div role="img" aria-label={title} className="h-full min-h-48">
          <PlotFigure chart={chart} onPick={onPick} />
        </div>
      )}
    </TileFrame>
  )
}
