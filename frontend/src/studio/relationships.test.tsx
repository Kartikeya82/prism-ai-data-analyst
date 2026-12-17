import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { RelationshipList } from './RelationshipEditor'
import type { LinkSuggestion } from './types'

// The link cards: a sound link shows its orphans as Unknown and can be confirmed; a refused one shows why and the
// duplicate keys and cannot be confirmed.

const ends = { main: { dataset_id: 's', column: 'customer_id' }, lookup: { dataset_id: 'c', column: 'customer_id' } }
const names = { main: { ...ends.main, name: 'sales' }, lookup: { ...ends.lookup, name: 'customers' } }
const sound: LinkSuggestion = {
  id: null, decision: 'proposed', ...ends,
  check: {
    ok: true, reasons: [], cardinality: 'many_to_one', ...names, duplicates: null,
    orphans: { total: 6000, matched: 5810, unknown: 190, missing_key: 40, unmatched_key_rows: 150, keys: [{ key: 'C9001', rows: 8 }], key_total: 20, more: 0, adds_up: true },
  },
}
const refused: LinkSuggestion = {
  id: null, decision: 'proposed', ...ends,
  check: {
    ok: false, reasons: ['customers holds the key more than once: C0007 (2 rows).'], cardinality: null, ...names, orphans: null,
    duplicates: { keys: [{ key: 'C0007', rows: 2 }], total: 21, more: 1, at_least: false },
  },
}
const none = { onConfirm: () => {}, onReject: () => {}, onRemove: () => {} }

describe('relationship cards', () => {
  it('a sound link says many to one, counts the Unknown rows and can be confirmed or rejected', () => {
    const html = renderToStaticMarkup(<RelationshipList items={[sound]} {...none} />)
    expect(html).toContain('sales.customer_id')
    expect(html).toContain('Many rows of sales to one row of customers')
    expect(html).toContain('190 of 6,000 rows')
    expect(html).toContain('show as Unknown')
    expect(html).toContain('150 name a key that is not in customers, 40 have no key')
    expect(html).toMatch(/<button[^>]*>Confirm link/)
    expect(html).toMatch(/<button[^>]*>Reject link/)
    expect(html).not.toContain('disabled')
  })
  it('a refused link shows the reason and the duplicate keys, and Confirm is disabled', () => {
    const html = renderToStaticMarkup(<RelationshipList items={[refused]} {...none} />)
    expect(html).toContain('role="alert"')
    expect(html).toContain('C0007 (2 rows)')
    expect(html).toContain('C0007: 2 rows')
    expect(html).toContain('and 1 more')
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>Confirm link/)
  })
  it('an accepted link offers to undo the decision, not to confirm it again', () => {
    const html = renderToStaticMarkup(<RelationshipList items={[{ ...sound, id: 'r1', decision: 'accepted' }]} {...none} />)
    expect(html).toContain('Undo decision')
    expect(html).not.toContain('Confirm link')
  })
  it('says so when there is nothing to link', () => {
    expect(renderToStaticMarkup(<RelationshipList items={[]} {...none} />)).toContain('No links found')
  })
})
