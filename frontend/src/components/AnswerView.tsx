import { useEffect, useRef } from 'react'
import { DataTable } from './DataTable'

export type Answer = {
  question: string
  finding: string
  finding_by_model: boolean
  method_citation: string
  code: string
  validation: 'pass' | 'warn' | 'fail'
  validation_note: string
  result: { columns: string[]; rows: unknown[][]; row_count: number } | null
}

const count = new Intl.NumberFormat('en-US')
const whole = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2, useGrouping: 'min2' })
const small = new Intl.NumberFormat('en-US', { maximumSignificantDigits: 3 })

function format(value: unknown) {
  if (typeof value === 'number') return (Math.abs(value) < 1 ? small : whole).format(value)
  return String(value).replace(/^(\d{4}-\d\d-\d\d)T00:00:00(\.000)?$/, '$1')
}

const CHECKS = { pass: 'Query check passed', warn: 'No rows returned', fail: 'Query did not run' }

export function AnswerView({ answer }: { answer: Answer }) {
  const top = useRef<HTMLDivElement>(null)
  // Where the results panel scrolls by itself, bring a new answer into view.
  useEffect(() => {
    top.current?.parentElement?.scrollTo({ top: 0 })
  }, [answer])

  const { result, validation } = answer
  const numeric = result?.columns.map((_, i) => result.rows.some((row) => row[i] !== null) && result.rows.every((row) => row[i] === null || typeof row[i] === 'number')) ?? []
  const title = result && (result.rows.length < result.row_count ? `First ${count.format(result.rows.length)} of ${count.format(result.row_count)} rows` : result.row_count === 1 ? '1 row' : `${count.format(result.row_count)} rows`)

  return (
    <div ref={top} className="mb-8 border-b border-line pb-8">
      <p className="text-sm break-words text-muted">You asked: {answer.question}</p>
      {/* Only the model's finding is set as a headline; Prism's own notices and error text are not. */}
      <h2 className={`mt-2 break-words ${answer.finding_by_model ? 'max-w-[32ch] text-2xl leading-[1.15] font-bold tracking-tight @lg:text-3xl' : 'max-w-[60ch] text-lg leading-snug font-semibold'}`}>{answer.finding}</h2>
      {answer.finding_by_model && <p className="mt-2 text-xs text-muted">Worded by the model from up to 50 result rows. The table comes straight from the query.</p>}

      {result && result.row_count > 0 && (
        <section className="card mt-5 min-w-0 p-5" aria-labelledby="answer-heading">
          <h3 id="answer-heading" className="text-lg font-semibold">
            Result: {title}
          </h3>
          <DataTable labelledBy="answer-heading" columns={result.columns} rows={result.rows} numeric={numeric} format={format} />
        </section>
      )}

      <div className="mt-3 grid gap-3 @lg:grid-cols-2">
        <section className="card min-w-0 p-5">
          <h3 className="font-semibold">Method</h3>
          <p className="mt-2 text-sm leading-relaxed text-muted">{answer.method_citation}</p>
          <details key={answer.code} className="mt-3 text-sm">
            <summary className="cursor-pointer font-semibold hover:text-accent">Show the query</summary>
            <pre tabIndex={0} className="mt-2 overflow-x-auto rounded-lg bg-soft p-4 font-mono text-[0.8125rem] leading-relaxed whitespace-pre-wrap">
              <code>{answer.code}</code>
            </pre>
          </details>
        </section>
        <section className="card p-5">
          <h3 className={`inline-flex items-center gap-2 rounded-md px-3 py-1 text-sm font-bold ${validation === 'pass' ? 'bg-pass-soft text-pass' : 'border border-line bg-soft'}`}>
            {validation === 'pass' && (
              <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden>
                <path d="m3 8.500 3.500 3.500L13 4.500" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            )}
            {CHECKS[validation]}
          </h3>
          <p className="mt-2 text-sm leading-relaxed text-muted">{answer.validation_note}</p>
        </section>
      </div>
    </div>
  )
}
