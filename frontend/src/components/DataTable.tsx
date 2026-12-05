type Props = {
  labelledBy: string
  columns: string[]
  rows: unknown[][]
  numeric: boolean[]
  format?: (value: unknown) => string
}

export function DataTable({ labelledBy, columns, rows, numeric, format = String }: Props) {
  return (
    <div role="region" aria-labelledby={labelledBy} tabIndex={0} className="mt-3 max-h-[28rem] overflow-auto">
      <table className="w-full text-sm tabular-nums">
        <thead>
          <tr>
            {columns.map((name, i) => (
              <th key={i} scope="col" className={`sticky top-0 border-b border-line bg-card px-3 py-2 font-semibold whitespace-nowrap text-muted ${numeric[i] ? 'text-right' : 'text-left'}`}>
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={r} className="border-b border-line hover:bg-soft">
              {row.map((value, i) => (
                <td key={i} title={value === null ? undefined : String(value)} className={`max-w-80 truncate px-3 py-2 ${numeric[i] ? 'text-right' : ''}`}>
                  {value === null ? <span className="text-muted">null</span> : format(value)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
