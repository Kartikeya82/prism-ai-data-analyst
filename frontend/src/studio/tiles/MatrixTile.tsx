import { cellStyle } from '../cellStyle'
import type { TileResult } from '../types'
import TileFrame from './TileFrame'

// A matrix: one measure for every pair of groups, with conditional formatting where the tile has rules.
export default function MatrixTile({ title, result, updating }: { title: string; result?: TileResult; updating?: boolean }) {
  const shown = (result?.display ?? []) as string[][]
  const rows = result?.row_labels
  return (
    <TileFrame title={title} result={result} updating={updating}>
      {rows ? (
        <div className="max-h-full overflow-auto">
          <table className="w-full text-left text-sm tabular-nums">
            <thead>
              <tr>
                <th className="sticky top-0 bg-[var(--card)] py-1 font-medium">{result?.measure}</th>
                {result?.column_labels?.map((c) => (
                  <th key={c} className="sticky top-0 bg-[var(--card)] py-1 text-right font-medium">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={row} className="border-t border-[var(--line)]">
                  <th className="py-1 font-normal">{row}</th>
                  {shown[i].map((cell, j) => (
                    <td key={j} className="py-1 text-right" style={cellStyle(result?.styles?.[i]?.[j])}>
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        result?.note && <p className="text-sm text-[var(--muted)]">{result.note}</p>
      )}
      {result?.notes?.map((note) => (
        <p key={note} className="mt-1 text-xs text-[var(--muted)]">
          {note}
        </p>
      ))}
    </TileFrame>
  )
}
