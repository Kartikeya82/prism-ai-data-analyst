import { QUESTION, REGIONS, millions } from '../example'

const FOLLOW_UPS = [
  'Split West by product category',
  'How did each region change by month?',
  'Which region has the most returns?',
]

// `loaded` names the user's own file; the example conversation is about the demo file only.
export function ChatPanel({ loaded }: { loaded?: string }) {
  return (
    <section aria-labelledby="chat-heading" className="card flex min-w-0 flex-col lg:min-h-0">
      <h2 id="chat-heading" className="border-b border-line px-5 py-4 text-lg font-semibold">
        Conversation
      </h2>
      <div className="flex-1 p-5 text-sm lg:overflow-y-auto">
        {loaded ? (
          <p className="leading-relaxed break-words text-muted">Asking questions about {loaded} is not built yet.</p>
        ) : (
          <>
            <p className="ml-auto w-fit max-w-[85%] rounded-xl rounded-br-sm bg-accent px-4 py-3 font-medium text-on-accent">
              {QUESTION}
            </p>
            <p className="mt-4 w-fit max-w-[90%] rounded-xl rounded-bl-sm bg-soft px-4 py-3 leading-relaxed">
              {REGIONS[0].name} has the highest revenue at {millions(REGIONS[0].revenue)}. The chart,
              method and query are in the workspace.
            </p>
            <h3 className="mt-8 font-semibold">Follow-up ideas</h3>
            <p className="mt-1 text-xs text-muted">Examples only. They cannot be asked yet.</p>
            <ul className="mt-3 list-disc space-y-2 pl-4 text-muted">
              {FOLLOW_UPS.map((question) => (
                <li key={question}>{question}</li>
              ))}
            </ul>
          </>
        )}
      </div>
      <form className="p-3" onSubmit={(event) => event.preventDefault()}>
        <div className="rounded-xl border border-line bg-soft p-3">
          <label htmlFor="question" className="sr-only">
            Your question
          </label>
          <textarea
            id="question"
            rows={2}
            disabled
            placeholder={loaded ? 'Ask a question' : 'Ask a follow-up'}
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
              className="cursor-not-allowed rounded-lg bg-accent px-5 py-2 text-sm font-bold text-on-accent opacity-60"
            >
              Ask
            </button>
          </div>
        </div>
      </form>
    </section>
  )
}
