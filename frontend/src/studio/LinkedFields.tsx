import { barOps, fieldParts, filterOps, firstMeasure, lookupFields } from './fieldNames'
import type { Spec } from './types'

// The text columns of the tables linked to this dashboard, grouped by the table they come from, each with a button to
// chart the first measure by it and one to filter by it. Open by default: once a link is accepted, this is what it is for.
// A row with no match in the table shows as Unknown.
export default function LinkedFields({ spec, disabled, onApply }: { spec: Spec; disabled?: boolean; onApply: (ops: unknown[], summary: string) => void }) {
  // The column a link joins on repeats the main table's own column, so it is not offered here.
  const keys = new Set((spec.relationships ?? []).map((r) => `${r.table}.${r.column}`))
  const fields = lookupFields(spec).filter((f) => !keys.has(f.field))
  if (!fields.length) return null
  const filtered = new Set((spec.filters ?? []).map((f) => f.field))
  const grouped = new Set((spec.dimensions ?? []).map((d) => d.field))
  const canChart = firstMeasure(spec) !== undefined
  const tables = [...new Set(fields.map((f) => f.table))]
  return (
    <details open className="card p-4 text-sm">
      <summary className="cursor-pointer">
        <span className="font-semibold">Linked fields</span>
        <span className="ml-2 text-[var(--muted)]">
          {fields.length} from {tables.length} linked {tables.length === 1 ? 'table' : 'tables'}: chart by one, or filter by it
        </span>
      </summary>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        {tables.map((table) => (
          <section key={table} aria-label={`Fields from ${table}`} className="rounded-lg border border-[var(--line)] px-3 py-2">
            <h3 className="font-semibold">{table}</h3>
            <ul>
              {fields
                .filter((f) => f.table === table)
                .map(({ field }) => {
                  const { column } = fieldParts(spec, field)
                  return (
                    <li key={field} className="flex items-center justify-between gap-2 border-t border-[var(--line)] py-1.5 first:border-t-0">
                      <span className="min-w-0 truncate">{column}</span>
                      <span className="flex shrink-0 gap-1.5">
                        <button type="button" className="card px-2.5 py-0.5 text-xs" aria-label={`Add bar chart by ${column} (${table})`} disabled={disabled || !canChart || grouped.has(field)} onClick={() => onApply(barOps(spec, field), `Chart by ${column} (${table})`)}>
                          {grouped.has(field) ? 'Charted' : 'Chart'}
                        </button>
                        <button type="button" className="card px-2.5 py-0.5 text-xs" aria-label={`Add filter on ${column} (${table})`} disabled={disabled || filtered.has(field)} onClick={() => onApply(filterOps(field), `Filter by ${column} (${table})`)}>
                          {filtered.has(field) ? 'Filtered' : 'Filter'}
                        </button>
                      </span>
                    </li>
                  )
                })}
            </ul>
          </section>
        ))}
      </div>
      <p className="mt-3 text-xs text-[var(--muted)]">Rows with no match in a linked table show as Unknown, so totals still add up.</p>
    </details>
  )
}
