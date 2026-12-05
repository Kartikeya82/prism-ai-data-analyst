import { fileSize } from '../format'
import type { Dataset } from './FileUpload'

const count = new Intl.NumberFormat('en-US')

export function DataPreview({ dataset }: { dataset: Dataset }) {
  const { schema, preview } = dataset
  const numeric = schema.columns.map((column) => column.type === 'numeric')
  const metrics = [
    ['Rows', count.format(schema.row_count)],
    ['Columns', count.format(schema.columns.length)],
    ['File size', fileSize(schema.file_size)],
  ]
  const shown = preview.rows.length
  const title =
    shown === 0 ? 'No rows' : shown === schema.row_count ? `All ${count.format(shown)} rows` : `First ${shown} of ${count.format(schema.row_count)} rows`

  return (
    <section aria-label="Results" className="@container min-w-0 rounded-xl border border-line bg-soft p-4 sm:p-6 lg:overflow-y-auto">
      <h2 className="text-lg font-semibold break-all">{dataset.name}</h2>
      <p className="mt-1 text-sm text-muted">Loaded on this computer. Nothing has been sent anywhere.</p>

      <dl className="mt-5 grid gap-3 @sm:grid-cols-3">
        {metrics.map(([label, value]) => (
          <div key={label} className="card flex flex-col p-4">
            <dt className="text-sm text-muted">{label}</dt>
            <dd className="mt-auto pt-1 text-2xl font-bold tracking-tight">{value}</dd>
          </div>
        ))}
      </dl>

      <section className="card mt-3 min-w-0 p-5" aria-labelledby="preview-heading">
        <h3 id="preview-heading" className="text-lg font-semibold">
          {title}
        </h3>
        <div role="region" aria-labelledby="preview-heading" tabIndex={0} className="mt-3 max-h-[28rem] overflow-auto">
          <table className="w-full text-sm tabular-nums">
            <thead>
              <tr>
                {preview.columns.map((name, i) => (
                  <th key={name} scope="col" className={`sticky top-0 border-b border-line bg-card px-3 py-2 font-semibold whitespace-nowrap text-muted ${numeric[i] ? 'text-right' : 'text-left'}`}>
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {preview.rows.map((row, r) => (
                <tr key={r} className="border-b border-line hover:bg-soft">
                  {row.map((value, i) => (
                    <td key={i} title={value === null ? undefined : String(value)} className={`max-w-80 truncate px-3 py-2 ${numeric[i] ? 'text-right' : ''}`}>
                      {value === null ? <span className="text-muted">null</span> : String(value)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </section>
  )
}
