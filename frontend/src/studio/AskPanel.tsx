import { useState } from 'react'
import { postJson } from '../api'
import type { Answer, Proposal } from './types'

// Plain-English edits: say what to change, read what it would do, then apply or cancel. A question
// with choices comes back when the request could mean more than one thing.

export function Reply({ answer, busy, onChoose, onApply, onCancel }: { answer: Answer; busy: boolean; onChoose: (request: string) => void; onApply: (p: Proposal) => void; onCancel: () => void }) {
  if (answer.kind === 'none') return <p role="status" className="text-sm">{answer.message}</p>
  if (answer.kind === 'ask') {
    return (
      <div role="group" aria-label={answer.question} className="grid gap-2 text-sm">
        <p>{answer.question}</p>
        <div className="flex flex-wrap gap-2">
          {answer.choices.map((c) => (
            <button key={c.label} type="button" className="card px-3 py-1" disabled={busy} onClick={() => onChoose(c.request)}>{c.label}</button>
          ))}
        </div>
      </div>
    )
  }
  return (
    <div className="grid gap-2 text-sm">
      <p className="font-medium">{answer.summary || 'Sets filter values.'} {answer.source === 'model' ? '(proposed by the model)' : ''}</p>
      <ul className="list-disc pl-5">
        {answer.lines.map((l) => <li key={l}>{l}</li>)}
      </ul>
      <div className="flex gap-2">
        <button type="button" className="card px-3 py-1" disabled={busy} onClick={() => onApply(answer)}>Apply</button>
        <button type="button" className="card px-3 py-1" disabled={busy} onClick={onCancel}>Cancel</button>
      </div>
    </div>
  )
}

export default function AskPanel({ dashboardId, disabled, onApply, page }: { dashboardId: string; disabled: boolean; onApply: (p: Proposal) => Promise<boolean>; page?: string }) {
  const [text, setText] = useState('')
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [busy, setBusy] = useState(false)

  const ask = async (request: string) => {
    if (!request.trim()) return
    setBusy(true)
    try {
      setAnswer(await postJson(`/api/studio/dashboards/${dashboardId}/ask`, { request, page })) // a tile asked for lands on the page on show
    } catch (e) {
      setAnswer({ kind: 'none', message: (e as Error).message })
    } finally {
      setBusy(false)
    }
  }
  const apply = async (p: Proposal) => {
    setBusy(true)
    if (await onApply(p)) { setAnswer(null); setText('') }
    setBusy(false)
  }

  return (
    <section aria-label="Ask for a change" className="card grid gap-2 p-3">
      <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); void ask(text) }}>
        <input aria-label="What should change?" className="min-w-64 flex-1 px-2 py-1" placeholder="Say what to change, for example: show top 5 products" value={text} disabled={disabled || busy} onChange={(e) => setText(e.target.value)} maxLength={500} />
        <button type="submit" className="card px-3 py-1" disabled={disabled || busy || !text.trim()}>{busy ? 'Working…' : 'Ask'}</button>
      </form>
      {answer && <Reply answer={answer} busy={busy} onChoose={(r) => { setText(r); void ask(r) }} onApply={(p) => void apply(p)} onCancel={() => setAnswer(null)} />}
    </section>
  )
}
