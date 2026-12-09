import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { postJson, request } from '../api'
import type { Turn } from '../chats'
import { ChatShell, UserBubble, ReplyBubble } from './ChatShell'
import { ErrorCard } from './ErrorCard'
import type { Dataset } from './FileUpload'

// One backend conversation per chat, so that a chat reopened later carries on where it was.
const sessions = new Map<string, string>()
export const sessionOf = (chatId: string) => sessions.get(chatId)
export const forgetSession = (chatId: string) => sessions.delete(chatId)
export async function ensureSession(chatId: string, dataset: Dataset) {
  const body = dataset.database ? { database: dataset.database.path, table: dataset.database.table } : { dataset_id: dataset.dataset_id }
  if (!sessions.has(chatId)) sessions.set(chatId, (await postJson('/sessions', body)).session_id as string)
  return sessions.get(chatId)!
}

// Shown in the reply bubble while an answer is on its way. The seconds are hidden from screen readers
// so that they are not read out every second.
function Thinking() {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(timer)
  }, [])
  return (
    <span className="flex items-center gap-3">
      <span className="demo-dots" aria-hidden>
        <i />
        <i />
        <i />
      </span>
      <span>Thinking…</span>
      <span aria-hidden className="text-xs text-muted tabular-nums">
        {seconds} s
      </span>
    </span>
  )
}

// The real conversation about one loaded file or database table. It is remounted when that changes.
export function LiveChat({ chatId, dataset, turns, onTurns }: { chatId?: string; dataset?: Dataset; turns: Turn[]; onTurns: (update: (before: Turn[]) => Turn[]) => void }) {
  const database = dataset?.database
  const about = database ? 'this table' : 'your file'
  const sample = dataset?.sample
  const source = database
    ? `Answering from the table ${database.table} in ${database.name} (SQLite, read-only)`
    : sample
      ? `Answering from ${sample.whole_table ? 'a copy of' : `a ${sample.sampled_rows}-row sample of`} the table ${sample.table} (PostgreSQL)`
      : dataset && `Answering from the file ${dataset.name}`
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [spark, setSpark] = useState(false)
  const [sparkState, setSparkState] = useState<{ state: string; reason: string | null } | null>(null)

  useEffect(() => {
    request('/engines/spark').then(setSparkState).catch(() => setSparkState(null))
  }, [busy])
  const end = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (turns.length) end.current?.scrollIntoView({ block: 'nearest' })
  }, [turns])

  const ask = async (question: string) => {
    if (!question || busy || !dataset || !chatId) return
    setBusy(true)
    setText('')
    onTurns((before) => [...before, { question }])
    const settle = (turn: Turn) => onTurns((before) => [...before.slice(0, -1), turn])
    try {
      const response = await postJson(`/sessions/${await ensureSession(chatId, dataset)}/message`, { message: question, engine: spark ? 'spark' : 'auto' })
      settle({ question, finding: response.finding, answer: { ...response, question } })
    } catch (failure) {
      const { message, status, suggestion, declined } = failure as Error & { status?: number; suggestion?: string; declined?: boolean }
      if (status === 404) sessions.delete(chatId)
      settle({ question, error: message, suggestion, declined })
      setText(question) // kept, so that it can be sent again
    } finally {
      setBusy(false)
    }
  }

  const send = (event: FormEvent) => {
    event.preventDefault()
    ask(text.trim())
  }

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }

  return (
    <ChatShell
      source={source}
      onSubmit={send}
      input={{ value: text, onChange: (event) => setText(event.target.value), onKeyDown, disabled: !dataset, readOnly: busy, maxLength: 2000, placeholder: `Ask about ${about}` }}
      note={
        dataset ? (
          <>
            Your question, the column names and up to 20 rows of the result go to the model provider set in .env.{' '}
            {sparkState && sparkState.state !== 'missing' && (
              <span className="mt-2 block">
                <label className="inline-flex cursor-pointer items-center gap-2 font-semibold text-ink">
                  <input type="checkbox" checked={spark} onChange={(event) => setSpark(event.target.checked)} />
                  Run on Spark
                </label>
                <span className="block">
                  {busy && spark && sparkState.state === 'off' ? 'Starting Spark, about 20 s. ' : ''}Parquet files only, so that Spark and DuckDB read the same types.
                </span>
              </span>
            )}
            {sparkState?.state === 'missing' && (
              <span className="mt-2 block" title={sparkState.reason ?? ''}>
                Spark is not available here.
              </span>
            )}
          </>
        ) : (
          'Load a file first.'
        )
      }
      action={busy ? 'Asking…' : 'Ask'}
      blocked={!dataset || busy || !text.trim()}
    >
      {turns.length === 0 && <p className="leading-relaxed text-muted">{dataset ? `Ask a question about ${about}, for example a total by group, or what columns are most correlated. Try “perform EDA on this dataset”.` : 'Load a file, then ask about it here.'}</p>}
      <div aria-live="polite" className="grid gap-4">
        {turns.map((turn, i) => (
          <div key={i}>
            <UserBubble>{turn.question}</UserBubble>
            {turn.error ? (
              <>
                <ErrorCard title={turn.declined ? 'Outside what this data can show' : 'Couldn’t answer'} message={turn.error} />
                {turn.suggestion && i === turns.length - 1 && (
                  <button type="button" disabled={busy} onClick={() => ask(turn.suggestion!)} className="mt-2 min-h-11 cursor-pointer rounded-lg border border-line bg-soft px-4 py-2 text-left font-semibold hover:border-accent disabled:cursor-wait disabled:text-muted">
                    Ask “{turn.suggestion}” instead
                  </button>
                )}
              </>
            ) : (
              <ReplyBubble>
                {turn.finding ?? (busy && i === turns.length - 1 ? <Thinking /> : 'The answer is in the results panel.')}
                {turn.finding && <span className="mt-2 block text-xs text-muted">The full answer is in the results panel.</span>}
              </ReplyBubble>
            )}
          </div>
        ))}
      </div>
      <div ref={end} />
    </ChatShell>
  )
}
