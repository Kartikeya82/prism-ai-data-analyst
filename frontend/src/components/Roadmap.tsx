import { useEffect, useRef } from 'react'

type Phase = { name: string; goal: string; summary: string; weeks: [string, string][] }

const DETAILS: Phase[] = [
  {
    name: 'Foundation',
    goal: '“show me total revenue by region”',
    summary: 'Load a file, ask about it in plain words, and get an answer with its method and a check.',
    weeks: [
      ['Project skeleton', 'The app, the server and the test setup.'],
      ['File loading and schema', 'CSV, Excel, Parquet and JSON; column types found by rules, not by a model.'],
      ['Queries and databases', 'DuckDB queries in a sandbox, and read-only connections to SQLite and PostgreSQL.'],
      ['The first question', 'A question becomes one SQL query through the orchestrator.'],
      ['Answer format and checkpoint', 'Every answer carries the finding, the method, the code and a check.'],
    ],
  },
  {
    name: 'Exploratory analysis',
    goal: '“perform EDA on this dataset”',
    summary: 'Statistics, outliers, correlations and distributions, each recomputed by independent code, with charts and a report.',
    weeks: [
      ['Descriptive statistics', 'Summaries per column, and outliers by the IQR rule or z-scores.'],
      ['Correlation and distributions', 'Pearson or Spearman chosen by a normality test; distribution fits and category counts.'],
      ['Charts', 'Histograms, box plots, scatter plots, heatmaps and bars, chosen by rule and checked against the data.'],
      ['The full report', 'One question runs every analysis; the report downloads as a single file that works offline.'],
    ],
  },
  {
    name: 'Cleaning, statistics and models',
    goal: '“predict whether an order will be returned”',
    summary: 'From raw data to a trained, explained model. Planned, not built.',
    weeks: [
      ['Data cleaning', 'Missing values, duplicates and type fixes.'],
      ['Encoding and scaling', 'Turning categories and ranges into model-ready columns.'],
      ['Hypothesis testing', 'Tests with the p-value, effect size and sample size shown.'],
      ['Regression', 'Linear regression with its coefficients and fit.'],
      ['Training and comparison', 'A fixed menu of classifiers and regressors, compared fairly.'],
      ['Explaining models', 'Which columns mattered, and why.'],
      ['Integration checkpoint', 'Raw file to trained model in one flow.'],
    ],
  },
  {
    name: 'Polish',
    goal: 'Reports, demos and a technical write-up',
    summary: 'Making it ready to show. Planned, not built.',
    weeks: [
      ['Reports and history', 'Downloadable reports of a whole session, and a history of analyses.'],
      ['Demo flows', 'Three demonstrations, polished and rehearsed.'],
      ['Write-up', 'The README, the technical write-up and the final submission.'],
    ],
  },
]

const TOTAL = DETAILS.reduce((sum, phase) => sum + phase.weeks.length, 0)
const before = (p: number) => DETAILS.slice(0, p).reduce((sum, phase) => sum + phase.weeks.length, 0)

// A glass panel for one phase. Its bar shows how much of the plan is behind the phase being
// viewed, so it fills going forward and drains going back.
export function PhaseDialog({ phase: p, open, built, onPhase, onClose }: { phase: number; open: boolean; built: number; onPhase: (p: number) => void; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const detail = DETAILS[p]

  useEffect(() => {
    const element = dialog.current
    if (!element) return
    if (open && !element.open) element.showModal()
    if (!open && element.open) element.close()
  }, [open])

  const reach = before(p) + detail.weeks.length
  const percent = Math.round((100 * reach) / TOTAL)
  return (
    <dialog
      ref={dialog}
      aria-labelledby="phase-title"
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && onClose()}
      className="glass-dialog m-auto w-[min(46rem,calc(100vw-2rem))] rounded-3xl p-0 text-ink"
    >
      <div className="p-6 sm:p-9">
        <div className="flex items-baseline justify-between gap-4 text-sm text-muted">
          <span>
            Phase {p + 1} of {DETAILS.length}
          </span>
          <span>
            Weeks {before(p) + 1} to {reach}
          </span>
        </div>
        <div role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} aria-label="Plan covered up to this phase" className="glass-track mt-3 h-4 overflow-hidden rounded-full">
          <div className="dialog-fill h-full rounded-full bg-accent" style={{ width: `${percent}%` }} />
        </div>
        <p className="mt-2 text-xs text-muted">
          {percent}% of the plan is covered up to the end of this phase; {Math.min(Math.max(built - before(p), 0), detail.weeks.length)} of its {detail.weeks.length} weeks are built.
        </p>

        <h3 id="phase-title" className="mt-7 text-3xl font-semibold tracking-tight">
          {detail.name}
        </h3>
        <p className="mt-2 max-w-[60ch] text-muted">{detail.summary}</p>
        <p className="mt-3 font-mono text-[0.8125rem]">{detail.goal}</p>
        <ol className="mt-6 grid gap-x-10 gap-y-4 sm:grid-cols-2">
          {detail.weeks.map(([title, text], w) => {
            const done = before(p) + w < built
            return (
              <li key={title} className="flex gap-3">
                <span aria-hidden className={`mt-1.5 size-2.5 shrink-0 rounded-full ${done ? 'bg-accent' : 'border border-muted'}`} />
                <span>
                  <span className="font-semibold">
                    Week {before(p) + w + 1}: {title}
                  </span>
                  <span className="sr-only">{done ? ' (built)' : ' (planned)'}</span>
                  <span className="block text-sm text-muted">{text}</span>
                </span>
              </li>
            )
          })}
        </ol>

        <div className="mt-8 flex items-center justify-between gap-3">
          <button type="button" disabled={p === 0} onClick={() => onPhase(p - 1)} className="glass-button min-h-11 cursor-pointer rounded-lg px-5 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-40">
            Previous
          </button>
          <button type="button" onClick={onClose} className="cursor-pointer text-sm font-semibold text-accent underline underline-offset-4">
            Close
          </button>
          <button type="button" disabled={p === DETAILS.length - 1} onClick={() => onPhase(p + 1)} className="glass-button min-h-11 cursor-pointer rounded-lg px-5 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-40">
            Next
          </button>
        </div>
      </div>
    </dialog>
  )
}
