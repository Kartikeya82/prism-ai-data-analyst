import { lazy, Suspense, useEffect, useRef } from 'react'
import type { Chart } from './ChartPanel'
import { DataTable } from './DataTable'

// Loaded only when an answer has charts, so that pages without them stay light.
const ChartPanel = lazy(() => import('./ChartPanel'))

type Table = { title?: string; columns: string[]; rows: unknown[][]; row_count: number }

export type Answer = {
  question: string
  finding: string
  finding_by_model: boolean
  method_citation: string
  code: string
  validation: 'pass' | 'warn' | 'fail'
  validation_note: string
  result: Table | null
  tool?: string // absent on the landing page's example
  tables?: Table[] // shown, but not sent to the model
  charts?: Chart[]
  checks?: { checked: number; discrepancies: { value: string; tool: unknown; verifier: unknown }[] } | null
}

const count = new Intl.NumberFormat('en-US')
const whole = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2, useGrouping: 'min2' })
const small = new Intl.NumberFormat('en-US', { maximumSignificantDigits: 3 })

function format(value: unknown) {
  if (typeof value === 'number') return (Math.abs(value) < 1 ? small : whole).format(value)
  return String(value).replace(/^(\d{4}-\d\d-\d\d)T00:00:00(\.000)?$/, '$1')
}

const QUERY_CHECKS = { pass: 'Query check passed', warn: 'No rows returned', fail: 'Query did not run' }
const ANALYSIS_CHECKS = { pass: 'Figures checked', warn: 'Nothing to check', fail: 'Analysis did not run' }

const isNumeric = (table: Table) => table.columns.map((_, i) => table.rows.some((row) => row[i] !== null) && table.rows.every((row) => row[i] === null || typeof row[i] === 'number'))

function AnswerTable({ table, id }: { table: Table; id: string }) {
  const rows = table.rows.length < table.row_count ? `First ${count.format(table.rows.length)} of ${count.format(table.row_count)} rows` : table.row_count === 1 ? '1 row' : `${count.format(table.row_count)} rows`
  return (
    <section className="card mt-3 min-w-0 p-5" aria-labelledby={id}>
      <h3 id={id} className="text-lg font-semibold">
        {table.title || `Result: ${rows}`}
      </h3>
      <DataTable labelledBy={id} columns={table.columns} rows={table.rows} numeric={isNumeric(table)} format={format} />
    </section>
  )
}

export function AnswerView({ answer }: { answer: Answer }) {
  const top = useRef<HTMLDivElement>(null)
  // Where the results panel scrolls by itself, bring a new answer into view.
  useEffect(() => {
    top.current?.parentElement?.scrollTo({ top: 0 })
  }, [answer])

  const { result, validation } = answer
  const analysis = answer.tool !== undefined && answer.tool !== 'run_sql_query'
  const differ = answer.checks?.discrepancies ?? []
  const verdict = analysis ? (differ.length ? 'Check failed' : ANALYSIS_CHECKS[validation]) : QUERY_CHECKS[validation]

  return (
    <div ref={top} className="mb-8 border-b border-line pb-8">
      <p className="text-sm break-words text-muted">You asked: {answer.question}</p>
      {/* Only the model's finding is set as a headline; Prism's own notices and error text are not. */}
      <h2 className={`mt-2 break-words ${answer.finding_by_model ? 'max-w-[32ch] text-2xl leading-[1.15] font-bold tracking-tight @lg:text-3xl' : 'max-w-[60ch] text-lg leading-snug font-semibold'}`}>{answer.finding}</h2>
      {answer.finding_by_model && <p className="mt-2 text-xs text-muted">Worded by the model from up to 50 result rows. The tables come straight from {analysis ? 'the analysis' : 'the query'}.</p>}

      {answer.charts && answer.charts.length > 0 && (
        <Suspense fallback={<p className="mt-5 text-sm text-muted">Drawing the charts…</p>}>
          <ChartPanel charts={answer.charts} />
        </Suspense>
      )}

      <div className="mt-2">
        {result && result.row_count > 0 && <AnswerTable table={result} id="answer-heading" />}
        {answer.tables?.map((table, i) => <AnswerTable key={`${answer.code}-${i}`} table={table} id={`answer-table-${i}`} />)}
      </div>

      <div className="mt-3 grid gap-3 @lg:grid-cols-2">
        <section className="card min-w-0 p-5">
          <h3 className="font-semibold">Method</h3>
          <p className="mt-2 text-sm leading-relaxed text-muted">{answer.method_citation}</p>
          <details key={answer.code} className="mt-3 text-sm">
            <summary className="cursor-pointer font-semibold hover:text-accent">{analysis ? 'Show the code' : 'Show the query'}</summary>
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
            {verdict}
          </h3>
          <p className="mt-2 text-sm leading-relaxed text-muted">{answer.validation_note}</p>
          {differ.length > 0 && (
            <ul className="mt-2 max-h-40 overflow-auto text-xs break-words">
              {differ.map((d) => (
                <li key={d.value}>
                  {d.value}: Prism {String(d.tool)}, check {String(d.verifier)}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  )
}
