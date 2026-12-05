import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { postJson } from '../api'
import type { Answer } from './AnswerView'
import { ChatShell, UserBubble, ReplyBubble } from './ChatShell'
import { ErrorCard } from './ErrorCard'

type Turn = { question: string; finding?: string; error?: string }

// The real conversation about one loaded file. It is remounted when another file is loaded.
export function LiveChat({ datasetId, onAnswer }: { datasetId?: string; onAnswer: (answer: Answer) => void }) {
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
    if (!question || busy || !datasetId) return
    setBusy(true)
    setText('')
    setTurns((before) => [...before, { question }])
    const settle = (turn: Turn) => setTurns((before) => [...before.slice(0, -1), turn])
    try {
      session.current ??= (await postJson('/sessions', { dataset_id: datasetId })).session_id as string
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
      onSubmit={send}
      input={{ value: text, onChange: (event) => setText(event.target.value), onKeyDown, disabled: !datasetId, readOnly: busy, maxLength: 2000, placeholder: 'Ask about your file' }}
      note={datasetId ? 'Your question, the column names and up to 50 result rows go to the model provider set in .env.' : 'Load a file first.'}
      action={busy ? 'Asking…' : 'Ask'}
      blocked={!datasetId || busy || !text.trim()}
    >
      {turns.length === 0 && <p className="leading-relaxed text-muted">{datasetId ? 'Ask a question about your file, for example a total by group.' : 'Load a file, then ask about it here.'}</p>}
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
