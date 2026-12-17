import { useState } from 'react'
import { postJson, request } from '../api'
import type { LinkSuggestion } from './types'

const n = (value: number) => value.toLocaleString('en-US')

// One proposed link, as a card: what it joins, why it is refused (with the duplicate keys), how many main rows
// match no lookup row and show as Unknown, and the buttons that decide it.
export function RelationshipList({ items, busy, onConfirm, onReject, onRemove }: {
  items: LinkSuggestion[]
  busy?: boolean
  onConfirm: (item: LinkSuggestion) => void
  onReject: (item: LinkSuggestion) => void
  onRemove: (item: LinkSuggestion) => void
}) {
  if (!items.length) return <p role="status" className="mt-2">No links found: no other dataset has a column of the same name that holds each value once.</p>
  return (
    <ul className="mt-2 grid gap-2">
      {items.map((item) => {
        const { check } = item
        const dups = check.duplicates
        const orphans = check.orphans
        return (
          <li key={`${item.main.column}>${item.lookup.dataset_id}.${item.lookup.column}`} className="card p-3">
            <p>
              <strong>{check.main.name}.{item.main.column}</strong> <span aria-hidden>→</span> <strong>{check.lookup.name}.{item.lookup.column}</strong>
              {' '}<span>({item.decision === 'proposed' ? 'proposed' : item.decision})</span>
            </p>
            {check.ok && <p>Many rows of {check.main.name} to one row of {check.lookup.name}. Filters on {check.lookup.name} reach {check.main.name}.</p>}
            {!check.ok && <p role="alert">{check.reasons.join(' ')}</p>}
            {dups && (
              <div>
                <p>Keys that appear more than once in {check.lookup.name}:</p>
                <ul className="list-disc pl-5">
                  {dups.keys.map((k) => <li key={k.key}>{k.key}: {n(k.rows)} rows</li>)}
                </ul>
                {dups.more > 0 && <p>and {n(dups.more)}{dups.at_least ? ' or more' : ''} more</p>}
              </div>
            )}
            {orphans && (
              <p role="status">
                {orphans.unknown === 0
                  ? `Every row of ${check.main.name} has a match.`
                  : `${n(orphans.unknown)} of ${n(orphans.total)} rows of ${check.main.name} have no match (${n(orphans.unmatched_key_rows)} name a key that is not in ${check.lookup.name}, ${n(orphans.missing_key)} have no key) and show as Unknown, so the totals still add up.`}
                {orphans.keys.length > 0 && ` Keys with no match: ${orphans.keys.slice(0, 5).map((k) => k.key).join(', ')}${orphans.key_total > 5 ? ` and ${n(orphans.key_total - 5)} more` : ''}.`}
              </p>
            )}
            <div className="mt-2 flex gap-2">
              {item.decision !== 'accepted' && <button type="button" className="card px-3 py-1" disabled={busy || !check.ok} onClick={() => onConfirm(item)}>Confirm link</button>}
              {item.decision === 'proposed' && <button type="button" className="card px-3 py-1" disabled={busy} onClick={() => onReject(item)}>Reject link</button>}
              {item.decision !== 'proposed' && <button type="button" className="card px-3 py-1" disabled={busy} onClick={() => onRemove(item)}>Undo decision</button>}
            </div>
          </li>
        )
      })}
    </ul>
  )
}

// Linking datasets, kept small: open it, and Prism proposes links from this dataset to the others; confirm or reject
// each. Nothing is asked of the backend until the section is opened.
export default function RelationshipEditor({ datasetId, disabled, onLinked }: { datasetId: string; disabled?: boolean; onLinked?: () => void }) {
  const [items, setItems] = useState<LinkSuggestion[] | null>(null)
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const load = async () => {
    setMessage('')
    try {
      setItems((await postJson('/api/studio/relationships/suggest', { main_dataset_id: datasetId })).suggestions)
    } catch (e) {
      setMessage((e as Error).message)
    }
  }
  const decide = async (item: LinkSuggestion, step: 'accept' | 'reject' | 'remove') => {
    setBusy(true)
    setMessage('')
    try {
      const ends = { main: item.main, lookup: item.lookup }
      if (step === 'accept') await postJson('/api/studio/relationships', ends)
      if (step === 'reject') await postJson('/api/studio/relationships/reject', ends)
      if (step === 'remove' && item.id) await request(`/api/studio/relationships/${item.id}`, { method: 'DELETE' })
      await load()
      if (step !== 'reject') onLinked?.() // a link confirmed (or undone) is copied into the dashboard so its fields can be picked
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <details className="text-sm" onToggle={(e) => { if ((e.currentTarget as HTMLDetailsElement).open && items === null) void load() }}>
      <summary className="cursor-pointer">Linked tables{items?.some((i) => i.decision === 'accepted') ? ` (${items.filter((i) => i.decision === 'accepted').length} linked)` : ''}</summary>
      {message && <p role="alert">{message}</p>}
      {items === null && !message && <p role="status" className="mt-2">Looking for links…</p>}
      {items && <RelationshipList items={items} busy={busy || disabled} onConfirm={(i) => void decide(i, 'accept')} onReject={(i) => void decide(i, 'reject')} onRemove={(i) => void decide(i, 'remove')} />}
    </details>
  )
}
