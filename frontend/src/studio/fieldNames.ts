import type { Spec } from './types'

// Fields of a linked table are written `table.column` in the spec (customers.segment). These helpers say which
// table a field comes from, and list the columns of the linked tables that can group or filter (text columns).

export type LinkedField = { field: string; table: string; column: string }

export function lookupFields(spec: Spec): LinkedField[] {
  return (spec.tables ?? []).flatMap((t) =>
    t.columns.filter((c) => c.type === 'categorical').map((c) => ({ field: `${t.alias}.${c.name}`, table: t.alias, column: c.name })),
  )
}

// The column and the table a field comes from; no table for a column of the main dataset.
export function fieldParts(spec: Spec, field: string): { column: string; table?: string } {
  const found = lookupFields(spec).find((f) => f.field === field)
  return found ? { column: found.column, table: found.table } : { column: field }
}

// How a field is named where it is picked or chosen: `segment · customers`, or the plain column of the main dataset.
export function fieldLabel(spec: Spec, field: string): string {
  const { column, table } = fieldParts(spec, field)
  return table ? `${column} · ${table}` : column
}

// The first plain measure of the dashboard: what a bar chart of a linked field shows.
export function firstMeasure(spec: Spec): string | undefined {
  const plain = ['sum', 'average', 'count', 'distinct_count', 'min', 'max']
  return (spec.measures ?? []).find((m) => plain.includes(m.op))?.id
}

// What the dashboard calls a measure: the title of the number tile that shows it ("Total amount"), else its id in words.
function measureName(spec: Spec, id: string): string {
  const shown = spec.tiles.find((t) => t.kind === 'kpi' && t.measure === id)?.title
  if (shown) return shown
  const words = id.replace(/_/g, ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

const slug = (field: string) => field.replace(/[^a-z0-9]+/gi, '_').toLowerCase()

// The patch that adds a filter on a linked field, or a dimension and a bar chart of it. Ids have no dot.
export function filterOps(field: string) {
  return [{ op: 'add', kind: 'filter', id: slug(field), value: { field, kind: 'category' } }]
}
export function barOps(spec: Spec, field: string) {
  const measure = firstMeasure(spec)
  if (!measure) return []
  const id = `by_${slug(field)}`
  return [
    { op: 'add', kind: 'dimension', id, value: { field } },
    { op: 'add', kind: 'tile', id: `bar_${slug(field)}`, value: { kind: 'bar', measure, dimension: id, title: `${measureName(spec, measure)} by ${fieldLabel(spec, field)}` } },
  ]
}
