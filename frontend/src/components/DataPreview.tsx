import type { ReactNode } from 'react'
import { fileSize } from '../format'
import { DataTable } from './DataTable'
import type { Dataset } from './FileUpload'
import { SchemaTable } from './SchemaTable'

const count = new Intl.NumberFormat('en-US')

// `children` is the latest answer about this data, shown above the preview.
export function DataPreview({ dataset, children, tools }: { dataset: Dataset; children?: ReactNode; tools?: ReactNode }) {
  const { schema, preview, database, sample } = dataset
  const numeric = schema.columns.map((column) => column.type === 'numeric')
  const metrics = [
    ['Rows', count.format(schema.row_count)],
    ['Columns', count.format(schema.columns.length)],
    [database ? 'Database size' : 'File size', fileSize(schema.file_size)],
  ]
  const shown = preview.rows.length
  const title =
    shown === 0 ? 'No rows' : shown === schema.row_count ? `All ${count.format(shown)} rows` : `First ${shown} of ${count.format(schema.row_count)} rows`

  return (
    <section aria-label="Results" className="@container min-w-0 rounded-xl border border-line bg-soft p-4 sm:p-6 lg:overflow-y-auto">
      {children}
      <h2 className="text-lg font-semibold break-all">{dataset.name}</h2>
      <p className="mt-1 text-sm break-words text-muted">
        {database ? `Read from ${database.name} for every question. The database is opened read-only and never changed.` : sample ? 'The sampled rows are saved on this computer.' : 'The file stays on this computer.'}
      </p>
      {sample && !sample.whole_table && (
        <p role="note" className="mt-3 rounded-lg border border-accent bg-card p-3 text-sm">
          Analysing a {sample.sampled_rows}-row sample of this table. For the full table, export it as CSV and reload.
        </p>
      )}
      {sample && sample.left_out.length > 0 && <p className="mt-1 text-sm break-words text-muted">Left out because they hold nested or binary data: {sample.left_out.join(', ')}.</p>}
      {database && database.left_out.length > 0 && <p className="mt-1 text-sm break-words text-muted">Left out because they hold binary data: {database.left_out.join(', ')}.</p>}

      <dl className="mt-5 grid gap-3 @sm:grid-cols-3">
        {metrics.map(([label, value]) => (
          <div key={label} className="card flex flex-col p-4">
            <dt className="text-sm text-muted">{label}</dt>
            <dd className="mt-auto pt-1 text-2xl font-bold tracking-tight">{value}</dd>
          </div>
        ))}
      </dl>

      <details className="card mt-3 p-5">
        <summary className="cursor-pointer text-lg font-semibold">Columns ({schema.columns.length})</summary>
        <div className="mt-3">
          <SchemaTable schema={schema} />
        </div>
      </details>
      {tools}

      <section className="card mt-3 min-w-0 p-5" aria-labelledby="preview-heading">
        <h3 id="preview-heading" className="text-lg font-semibold">
          {title}
        </h3>
        <DataTable labelledBy="preview-heading" columns={preview.columns} rows={preview.rows} numeric={numeric} />
      </section>
    </section>
  )
}
