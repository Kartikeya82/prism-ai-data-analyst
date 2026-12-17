import { cellStyle } from '../cellStyle'
import type { TileResult } from '../types'
import TileFrame from './TileFrame'

export default function TableTile({ title, result, updating }: { title: string; result?: TileResult; updating?: boolean }) {
  const shown = (result?.display ?? []) as string[][]
  return (
    <TileFrame title={title} result={result} updating={updating}>
      <div className="max-h-full overflow-auto">
        <table className="w-full text-left text-sm tabular-nums">
          <thead>
            <tr>
              {result?.columns?.map((c, i) => (
                <th key={c.id} className={`sticky top-0 bg-[var(--card)] py-1 font-medium ${i ? 'text-right' : ''}`}>
                  {c.title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((row, r) => (
              <tr key={row[0]} className="border-t border-[var(--line)]">
                {row.map((cell, i) => (
                  <td key={i} className={`py-1 ${i ? 'text-right' : ''}`} style={cellStyle(result?.styles?.[r]?.[i])}>
                    {cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {result?.notes?.map((note) => (
        <p key={note} className="mt-1 text-xs text-[var(--muted)]">
          {note}
        </p>
      ))}
    </TileFrame>
  )
}
