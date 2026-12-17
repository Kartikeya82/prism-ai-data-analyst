import type { FormEvent, KeyboardEvent, ReactNode, TextareaHTMLAttributes } from 'react'

export const UserBubble = ({ children }: { children: ReactNode }) => (
  <p className="ml-auto w-fit max-w-[85%] rounded-xl rounded-br-sm bg-accent px-4 py-3 font-medium break-words whitespace-pre-wrap text-on-accent">{children}</p>
)

export const ReplyBubble = ({ children }: { children: ReactNode }) => (
  <div className="mt-4 w-fit max-w-[90%] rounded-xl rounded-bl-sm bg-soft px-4 py-3 leading-relaxed break-words">{children}</div>
)

// Enter sends the question; Shift+Enter adds a line.
export function submitOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
    event.preventDefault()
    event.currentTarget.form?.requestSubmit()
  }
}

type Props = {
  children: ReactNode
  input: TextareaHTMLAttributes<HTMLTextAreaElement>
  note: ReactNode
  action: string
  blocked: boolean
  onSubmit: (event: FormEvent) => void
  source?: string // what the answers come from
}

// The conversation panel: messages above, the question box below.
export function ChatShell({ children, input, note, action, blocked, onSubmit, source }: Props) {
  return (
    <section aria-labelledby="chat-heading" className="card flex min-w-0 flex-col lg:min-h-0">
      <div className="border-b border-line px-5 py-4">
        <h2 id="chat-heading" className="text-lg font-semibold">
          Conversation
        </h2>
        {source && <p className="mt-1 text-xs break-words text-muted">{source}</p>}
      </div>
      <div className="flex-1 p-5 text-sm lg:overflow-y-auto">{children}</div>
      <form className="p-3" onSubmit={onSubmit}>
        <div className="rounded-xl border border-line bg-soft p-3">
          <label htmlFor="question" className="sr-only">
            Your question
          </label>
          <textarea id="question" rows={2} aria-describedby="question-note" className="w-full resize-none bg-transparent px-1 text-sm placeholder:text-muted disabled:cursor-not-allowed" {...input} />
          <div className="flex items-center justify-between gap-3">
            <p id="question-note" className="text-xs text-muted">
              {note}
            </p>
            <button type="submit" disabled={blocked} className="min-h-11 shrink-0 cursor-pointer rounded-lg bg-accent px-5 py-2 text-sm font-bold text-on-accent disabled:cursor-not-allowed disabled:opacity-60">
              {action}
            </button>
          </div>
        </div>
      </form>
    </section>
  )
}
