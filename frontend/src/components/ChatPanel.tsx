const QUESTIONS = [
  'Show me total revenue by region',
  'Which product category has the most returns?',
  'How did monthly revenue change over 2025?',
]

export function ChatPanel() {
  return (
    <section
      aria-labelledby="ask-heading"
      className="flex flex-col border-b border-rule bg-panel lg:min-h-0 lg:border-r lg:border-b-0"
    >
      <div className="flex-1 p-4 sm:p-6 lg:overflow-y-auto">
        <h2 id="ask-heading" className="text-xl font-bold tracking-tight">
          Ask your data
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-muted">
          Questions go here. Each answer opens as a record in the workspace, with its method and
          query.
        </p>
        <h3 className="mt-8 text-sm font-semibold">Questions the demo dataset can answer</h3>
        <ul className="mt-2 divide-y divide-rule border-y border-rule text-sm">
          {QUESTIONS.map((question) => (
            <li key={question} className="py-3">
              {question}
            </li>
          ))}
        </ul>
      </div>
      <form className="border-t border-rule p-4 sm:px-6" onSubmit={(event) => event.preventDefault()}>
        <label htmlFor="question" className="text-sm font-semibold">
          Your question
        </label>
        <textarea
          id="question"
          rows={3}
          disabled
          placeholder="Load a dataset first"
          aria-describedby="question-note"
          className="mt-2 w-full resize-none rounded-md border border-rule bg-sheet p-3 text-sm placeholder:text-muted disabled:cursor-not-allowed"
        />
        <div className="mt-2 flex items-center justify-between gap-3">
          <p id="question-note" className="text-xs text-muted">
            Asking is not built yet.
          </p>
          <button type="submit" disabled className="btn-primary">
            Ask
          </button>
        </div>
      </form>
    </section>
  )
}
