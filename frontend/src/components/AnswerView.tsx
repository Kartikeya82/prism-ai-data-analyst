import { lazy, Suspense, useEffect, useRef } from 'react'
import type { Chart } from './ChartPanel'
import { AnswerTable, type Table } from './AnswerTable'
import { CleaningApproval, type Cleaning } from './CleaningApproval'
import { ReportView, type Section } from './ReportView'

// Loaded only when an answer has charts, so that pages without them stay light.
const ChartPanel = lazy(() => import('./ChartPanel'))

// 0.4 s, 12 s, 4 min 12 s
const took = (seconds: number) => (seconds < 10 ? `${seconds.toFixed(1)} s` : seconds < 60 ? `${Math.round(seconds)} s` : `${Math.floor(seconds / 60)} min ${Math.round(seconds % 60)} s`)

export type Answer = {
  answer_id?: string // absent on answers saved before reports existed
  question: string
  finding: string
  finding_by_model: boolean
  finding_by_rule?: boolean // written by rule from the checked figures
  method_citation: string
  engine?: { name: string; reason: string } | null
  seconds?: number // how long the answer took; absent on answers saved before this was kept
  code: string
  validation: 'pass' | 'warn' | 'fail'
  validation_note: string
  warning?: string | null // a column the user named is not in what ran
  result: Table | null
  tool?: string // absent on the landing page's example
  tables?: Table[] // shown, but not sent to the model
  charts?: Chart[]
  sections?: Section[] | null // a full report
  report_url?: string
  cleaning?: Cleaning | null // proposed cleaning steps, to approve
  plan_id?: string | null
  version?: { number: number; rows_before: number; rows_after: number } // a cleaned version was saved
  checks?: { checked: number; discrepancies: { value: string; tool: unknown; verifier: unknown }[] } | null
}

const QUERY_CHECKS = { pass: 'Not recounted', warn: 'No rows returned', fail: 'Query did not run' }
const ANALYSIS_CHECKS = { pass: 'Figures checked', warn: 'Nothing to check', fail: 'Analysis did not run' }

export function AnswerView({ answer, onApply }: { answer: Answer; onApply?: (planId: string, approved: string[]) => Promise<void> }) {
  const top = useRef<HTMLDivElement>(null)
  // Where the results panel scrolls by itself, bring a new answer into view.
  useEffect(() => {
    top.current?.parentElement?.scrollTo({ top: 0 })
  }, [answer])

  const { result, validation } = answer
  const analysis = answer.tool !== undefined && answer.tool !== 'run_sql_query'
  const differ = answer.checks?.discrepancies ?? []
  const recounted = !analysis && validation === 'pass' && Boolean(answer.checks)
  const verdict = analysis ? (differ.length ? 'Check failed' : ANALYSIS_CHECKS[validation]) : differ.length ? 'Recount did not match' : recounted ? 'Figures recounted' : QUERY_CHECKS[validation]
  // A tick only where figures were really computed a second time.
  const ticked = validation === 'pass' && (analysis || recounted)

  return (
    <div ref={top} className="mb-8 border-b border-line pb-8">
      <p className="text-sm break-words text-muted">You asked: {answer.question}</p>
      {answer.warning && (
        <div role="alert" className="mt-3 rounded-lg border-2 border-accent bg-soft p-3 text-sm leading-relaxed break-words">
          <p className="font-bold">This may not answer your question</p>
          <p className="mt-1">{answer.warning}</p>
        </div>
      )}
      {/* Only the model's finding is set as a headline; Prism's own notices and error text are not. */}
      <h2 className={`mt-2 break-words ${(answer.finding_by_model || answer.finding_by_rule) ? 'max-w-[32ch] text-2xl leading-[1.15] font-bold tracking-tight @lg:text-3xl' : 'max-w-[60ch] text-lg leading-snug font-semibold'}`}>{answer.finding}</h2>
      {answer.finding_by_model && <p className="mt-2 text-xs text-muted">Worded by the model from up to 20 rows of the result. The tables come straight from {analysis ? 'the analysis' : 'the query'}.</p>}
      {answer.seconds !== undefined && <p className="mt-1 text-xs text-muted">Took {took(answer.seconds)}.</p>}

      {answer.answer_id && (
        <a href={`/chats/report/${answer.answer_id}`} download="prism-report.html" className="cta mt-4 inline-flex min-h-11 items-center rounded-lg border border-line bg-card px-4 text-sm font-semibold">
          Download this answer (one HTML file)
        </a>
      )}

      {answer.sections && <ReportView sections={answer.sections} scope={`report-${answer.question.length}`} reportUrl={answer.report_url} />}

      {answer.charts && answer.charts.length > 0 && (
        <Suspense fallback={<p className="mt-5 text-sm text-muted">Drawing the charts…</p>}>
          <ChartPanel charts={answer.charts} />
        </Suspense>
      )}

      {answer.cleaning && answer.cleaning.steps.length > 0 && answer.plan_id && onApply && (
        <CleaningApproval key={answer.plan_id} cleaning={answer.cleaning} onApply={(approved) => onApply(answer.plan_id as string, approved)} />
      )}

      <div className="mt-2">
        {result && result.row_count > 0 && !answer.sections && !answer.cleaning?.steps.length && <AnswerTable table={result} id="answer-heading" />}
        {answer.tables?.map((table, i) => <AnswerTable key={`${answer.code}-${i}`} table={table} id={`answer-table-${i}`} />)}
      </div>

      <div className="mt-3 grid gap-3 @lg:grid-cols-2">
        <section className="card min-w-0 p-5">
          <h3 className="font-semibold">Method</h3>
          <p className="mt-2 text-sm leading-relaxed text-muted">{answer.method_citation}</p>
          {answer.engine && <p className="mt-1 text-sm text-muted">Engine: {answer.engine.name}, because {answer.engine.reason}.</p>}
          <details key={answer.code} className="mt-3 text-sm">
            <summary className="cursor-pointer font-semibold hover:text-accent">{analysis ? 'Show the code' : 'Show the query'}</summary>
            <pre tabIndex={0} className="mt-2 overflow-x-auto rounded-lg bg-soft p-4 font-mono text-[0.8125rem] leading-relaxed whitespace-pre-wrap">
              <code>{answer.code}</code>
            </pre>
          </details>
        </section>
        <section className="card p-5">
          <h3 className={`inline-flex items-center gap-2 rounded-md px-3 py-1 text-sm font-bold ${ticked ? 'bg-pass-soft text-pass' : 'border border-line bg-soft'}`}>
            {ticked && (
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
