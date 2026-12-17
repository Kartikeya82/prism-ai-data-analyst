import { barOps, fieldParts, filterOps, firstMeasure, lookupFields } from './fieldNames'
import type { Spec } from './types'

// The text columns of the tables linked to this dashboard, each named with the table it comes from, with a button to
// filter by it and one to chart the first measure by it. A row with no match in the table shows as Unknown.
export default function LinkedFields({ spec, disabled, onApply }: { spec: Spec; disabled?: boolean; onApply: (ops: unknown[], summary: string) => void }) {
  const fields = lookupFields(spec)
  if (!fields.length) return null
  const filtered = new Set((spec.filters ?? []).map((f) => f.field))
  const grouped = new Set((spec.dimensions ?? []).map((d) => d.field))
  const canChart = firstMeasure(spec) !== undefined
  return (
    <details className="text-sm">
      <summary className="cursor-pointer">Fields from linked tables ({fields.length})</summary>
      <ul className="mt-2 grid gap-1">
        {fields.map(({ field }) => {
          const { column, table } = fieldParts(spec, field)
          return (
            <li key={field} className="flex flex-wrap items-center gap-2">
              <span>
                {column} <span className="text-[var(--muted)]">from {table}</span>
              </span>
              <button type="button" className="card px-3 py-1" disabled={disabled || filtered.has(field)} onClick={() => onApply(filterOps(field), `Filter by ${column} (${table})`)}>
                Add filter
              </button>
              <button type="button" className="card px-3 py-1" disabled={disabled || !canChart || grouped.has(field)} onClick={() => onApply(barOps(spec, field), `Chart by ${column} (${table})`)}>
                Add bar chart
              </button>
            </li>
          )
        })}
      </ul>
      <p className="mt-2 text-[var(--muted)]">Rows with no match in a linked table show as Unknown, so totals still add up.</p>
    </details>
  )
}
