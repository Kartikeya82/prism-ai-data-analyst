import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { postJson } from '../api'
import type { Answer } from './AnswerView'
import { ChatShell, UserBubble, ReplyBubble } from './ChatShell'
import { ErrorCard } from './ErrorCard'
import type { Dataset } from './FileUpload'

type Turn = { question: string; finding?: string; error?: string }

// The real conversation about one loaded file or database table. It is remounted when that changes.
export function LiveChat({ dataset, onAnswer }: { dataset?: Dataset; onAnswer: (answer: Answer) => void }) {
  const database = dataset?.database
  const about = database ? 'this table' : 'your file'
  const source = database ? `Answering from the table ${database.table} in ${database.name} (SQLite, read-only)` : dataset && `Answering from the file ${dataset.name}`
  const [turns, setTurns] = useState<Turn[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const session = useRef<string | null>(null)
  const end = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (turns.length) end.current?.scrollIntoView({ block: 'nearest' })
  }, [turns])

  const send = async (event: FormEvent) => {
    event.preventDefault()
    const question = text.trim()
    if (!question || busy || !dataset) return
    setBusy(true)
    setText('')
    setTurns((before) => [...before, { question }])
    const settle = (turn: Turn) => setTurns((before) => [...before.slice(0, -1), turn])
    try {
      const body = database ? { database: database.path, table: database.table } : { dataset_id: dataset.dataset_id }
      session.current ??= (await postJson('/sessions', body)).session_id as string
      const response = await postJson(`/sessions/${session.current}/message`, { message: question })
      settle({ question, finding: response.finding })
      onAnswer({ ...response, question })
    } catch (failure) {
      const { message, status } = failure as Error & { status?: number }
      if (status === 404) session.current = null
      settle({ question, error: message })
      setText(question) // kept, so that it can be sent again
    } finally {
      setBusy(false)
    }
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
      note={dataset ? 'Your question, the column names and up to 50 rows of the result go to the model provider set in .env.' : 'Load a file first.'}
      action={busy ? 'Asking…' : 'Ask'}
      blocked={!dataset || busy || !text.trim()}
    >
      {turns.length === 0 && <p className="leading-relaxed text-muted">{dataset ? `Ask a question about ${about}, for example a total by group, or what columns are most correlated. Try “perform EDA on this dataset”.` : 'Load a file, then ask about it here.'}</p>}
      <div aria-live="polite" className="grid gap-4">
        {turns.map((turn, i) => (
          <div key={i}>
            <UserBubble>{turn.question}</UserBubble>
            {turn.error ? (
              <ErrorCard title="Couldn’t answer" message={turn.error} />
            ) : (
              <ReplyBubble>
                {turn.finding ?? 'Working on it. This can take up to a minute.'}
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
