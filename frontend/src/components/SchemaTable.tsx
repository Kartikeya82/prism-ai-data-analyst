import { Fragment } from 'react'
import type { Schema } from './FileUpload'

function nullShare(count: number, rows: number) {
  if (count === 0) return '0%'
  const percent = (count / rows) * 100
  return percent < 0.1 ? '<0.1%' : `${percent.toFixed(1)}%`
}

export function SchemaTable({ schema }: { schema: Schema }) {
  return (
    <table className="w-full text-xs">
      <caption className="sr-only">Columns, their types and share of missing values</caption>
      <thead>
        <tr className="border-b border-line text-left text-muted">
          <th scope="col" className="py-1.5 pr-2 font-semibold">Column</th>
          <th scope="col" className="py-1.5 pr-2 font-semibold">Type</th>
          <th scope="col" className="py-1.5 text-right font-semibold">Null</th>
        </tr>
      </thead>
      <tbody>
        {schema.columns.map((column) => (
          <tr key={column.name} className="border-b border-line align-top hover:bg-card">
            <th scope="row" className="py-1.5 pr-2 text-left font-medium [overflow-wrap:anywhere]">
              {/* Long names wrap after an underscore first. */}
              {column.name.split(/(?<=_)/).map((part, i) => (
                <Fragment key={i}>
                  {part}
                  <wbr />
                </Fragment>
              ))}
            </th>
            <td className="py-1.5 pr-2 text-muted">{column.type}</td>
            <td className="py-1.5 text-right text-muted tabular-nums">{nullShare(column.null_count, schema.row_count)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
