import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import FilterBar from './FilterBar'
import LinkedFields from './LinkedFields'
import { barOps, fieldLabel, fieldParts, filterOps, lookupFields } from './fieldNames'
import type { Spec } from './types'

// Fields of a linked table are named with the table they come from, wherever they are picked or chosen; only text
// columns can group or filter; the patches they make are ordinary spec edits whose ids have no dot.

const spec = {
  filters: [{ id: 'customers_segment', field: 'customers.segment', kind: 'category' }, { id: 'region', field: 'region', kind: 'category' }],
  dimensions: [],
  measures: [{ id: 'revenue', op: 'sum' }],
  tiles: [],
  layout: [],
  tables: [
    {
      alias: 'customers',
      dataset_id: 'c',
      version: 'v1',
      columns: [
        { name: 'customer_id', type: 'categorical' },
        { name: 'segment', type: 'categorical' },
        { name: 'age', type: 'numeric' },
      ],
    },
  ],
  relationships: [{ main_column: 'customer_id', table: 'customers', column: 'customer_id' }],
} as unknown as Spec
const none = { tables: [] } as unknown as Spec

describe('fields of linked tables', () => {
  it('lists the text columns of each linked table and no number column', () => {
    expect(lookupFields(spec).map((f) => f.field)).toEqual(['customers.customer_id', 'customers.segment'])
  })
  it('says which table a field comes from, and nothing for a column of the main dataset', () => {
    expect(fieldParts(spec, 'customers.segment')).toEqual({ column: 'segment', table: 'customers' })
    expect(fieldLabel(spec, 'customers.segment')).toBe('segment · customers')
    expect(fieldLabel(spec, 'region')).toBe('region')
  })
  it('the filter bar names a linked field with its table', () => {
    const html = renderToStaticMarkup(<FilterBar spec={spec} state={{ filters: {}, selections: {} }} choices={{}} onAction={() => {}} />)
    expect(html).toContain('segment · customers')
    expect(html).toContain('<span>region</span>')
  })
  it('the section lists each field with its table and buttons to filter and chart', () => {
    const html = renderToStaticMarkup(<LinkedFields spec={spec} onApply={() => {}} />)
    expect(html).toContain('Linked fields')
    expect(html).toContain('1 from 1 linked table') // customer_id is the link key: not offered
    expect(html).toContain('<details open')
    expect(html).toContain('segment')
    expect(html).toContain('<h3 class="font-semibold">customers</h3>')
    expect(html).toContain('show as Unknown')
    expect(html.match(/Add bar chart by/g)).toHaveLength(1)
  })
  it('a field that is already a filter cannot be added again; nothing is shown without links', () => {
    const html = renderToStaticMarkup(<LinkedFields spec={spec} onApply={() => {}} />)
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>Filtered/) // customers.segment is already filtered
    expect(renderToStaticMarkup(<LinkedFields spec={none} onApply={() => {}} />)).toBe('')
  })
  it('is disabled when the dashboard is read-only or broken', () => {
    const html = renderToStaticMarkup(<LinkedFields spec={spec} disabled onApply={() => {}} />)
    expect(html.match(/disabled=""/g)).toHaveLength(2)
  })
  it('the patches are ordinary operations with ids that have no dot', () => {
    expect(filterOps('customers.segment')).toEqual([{ op: 'add', kind: 'filter', id: 'customers_segment', value: { field: 'customers.segment', kind: 'category' } }])
    const ops = barOps(spec, 'customers.segment') as { id: string; value: Record<string, unknown> }[]
    expect(ops.map((o) => o.id)).toEqual(['by_customers_segment', 'bar_customers_segment'])
    expect(ops[1].value).toMatchObject({ kind: 'bar', measure: 'revenue', dimension: 'by_customers_segment' })
    expect(ops[1].value.title).toBe('Revenue by segment · customers') // the measure's words, not its id
    expect(JSON.stringify(ops)).not.toMatch(/"id":"[^"]*\./)
    expect(barOps({ ...spec, measures: [] } as unknown as Spec, 'customers.segment')).toEqual([])
  })
})
