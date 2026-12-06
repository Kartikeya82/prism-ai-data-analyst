import { DataTable } from './DataTable'

export type Table = { title?: string; columns: string[]; rows: unknown[][]; row_count: number }

const count = new Intl.NumberFormat('en-US')
const whole = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2, useGrouping: 'min2' })
const small = new Intl.NumberFormat('en-US', { maximumSignificantDigits: 3 })

function format(value: unknown) {
  if (value === null) return '–'
  if (typeof value === 'number') return (Math.abs(value) < 1 ? small : whole).format(value)
  return String(value).replace(/^(\d{4}-\d\d-\d\d)T00:00:00(\.000)?$/, '$1')
}

const isNumeric = (table: Table) => table.columns.map((_, i) => table.rows.some((row) => row[i] !== null) && table.rows.every((row) => row[i] === null || typeof row[i] === 'number'))

export function AnswerTable({ table, id }: { table: Table; id: string }) {
  const rows = table.rows.length < table.row_count ? `First ${count.format(table.rows.length)} of ${count.format(table.row_count)} rows` : table.row_count === 1 ? '1 row' : `${count.format(table.row_count)} rows`
  return (
    <section className="card mt-3 min-w-0 p-5" aria-labelledby={id}>
      <h3 id={id} className="text-lg font-semibold">
        {table.title || `Result: ${rows}`}
      </h3>
      <DataTable labelledBy={id} columns={table.columns} rows={table.rows} numeric={isNumeric(table)} format={format} />
    </section>
  )
}
