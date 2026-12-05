import { QUESTION, REGIONS, millions } from '../example'

const FOLLOW_UPS = [
  'Split West by product category',
  'How did each region change by month?',
  'Which region has the most returns?',
]

export function ChatPanel() {
  return (
    <section aria-labelledby="chat-heading" className="card flex min-w-0 flex-col lg:min-h-0">
      <h2 id="chat-heading" className="border-b border-line px-5 py-4 text-lg font-semibold">
        Conversation
      </h2>
      <div className="flex-1 p-5 text-sm lg:overflow-y-auto">
        <p className="ml-auto w-fit max-w-[85%] rounded-3xl rounded-br-md bg-accent px-4 py-3 font-medium text-on-accent">
          {QUESTION}
        </p>
        <p className="mt-4 w-fit max-w-[90%] rounded-3xl rounded-bl-md bg-soft px-4 py-3 leading-relaxed">
          {REGIONS[0].name} has the highest revenue at {millions(REGIONS[0].revenue)}. The chart,
          method and query are in the workspace.
        </p>
        <h3 className="mt-8 font-semibold">Follow-up ideas</h3>
        <ul className="mt-2 space-y-2">
          {FOLLOW_UPS.map((question) => (
            <li key={question} className="rounded-2xl border border-line px-4 py-3">
              {question}
            </li>
          ))}
        </ul>
      </div>
      <form className="p-3" onSubmit={(event) => event.preventDefault()}>
        <div className="rounded-3xl border border-line bg-soft p-3">
          <label htmlFor="question" className="sr-only">
            Your question
          </label>
          <textarea
            id="question"
            rows={2}
            disabled
            placeholder="Ask a follow-up"
            aria-describedby="question-note"
            className="w-full resize-none bg-transparent px-1 text-sm placeholder:text-muted disabled:cursor-not-allowed"
          />
          <div className="flex items-center justify-between gap-3">
            <p id="question-note" className="text-xs text-muted">
              Asking is not built yet.
            </p>
            <button
              type="submit"
              disabled
              className="cursor-not-allowed rounded-full bg-accent px-6 py-2 text-sm font-bold text-on-accent opacity-60"
            >
              Ask
            </button>
          </div>
        </div>
      </form>
    </section>
  )
}
