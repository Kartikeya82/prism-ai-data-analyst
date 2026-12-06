import { useEffect, useId, useState, type CSSProperties } from 'react'

// Raise this as weeks pass their check; the bar fills to match.
export const WEEKS_BUILT = 9

type Phase = { name: string; goal: string; summary: string; weeks: [string, string][] }

const PHASES: Phase[] = [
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

const TOTAL = PHASES.reduce((sum, phase) => sum + phase.weeks.length, 0)
const first = (p: number) => PHASES.slice(0, p).reduce((sum, phase) => sum + phase.weeks.length, 0)

export function Roadmap() {
  const [open, setOpen] = useState<number | null>(null)
  const panel = useId()

  useEffect(() => {
    const close = (event: KeyboardEvent) => event.key === 'Escape' && setOpen(null)
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [])

  const percent = Math.round((100 * WEEKS_BUILT) / TOTAL)
  return (
    <div className="relative mt-14">
      {/* Something for the glass to blur: a soft light behind the built part of the bar. */}
      <div aria-hidden className="pointer-events-none absolute -top-6 left-0 h-[26rem] rounded-full bg-accent opacity-25 blur-3xl" style={{ width: `${percent}%` }} />
      <p className="relative mb-4 flex items-baseline justify-between gap-4 text-sm text-muted">
        <span>
          <strong className="font-display text-3xl text-ink">{percent}%</strong> built: {WEEKS_BUILT} of {TOTAL} weeks
        </span>
        <span>Select a phase for what it covers</span>
      </p>
      <div className="relative flex gap-2" role="group" aria-label="Phases">
        {PHASES.map((phase, p) => {
          const built = Math.min(Math.max(WEEKS_BUILT - first(p), 0), phase.weeks.length)
          const share = built / phase.weeks.length
          const label = share === 1 ? 'built' : share === 0 ? 'not started' : 'in progress'
          return (
            <button
              key={phase.name}
              type="button"
              aria-expanded={open === p}
              aria-controls={panel}
              onClick={() => setOpen(open === p ? null : p)}
              style={{ flex: phase.weeks.length, '--i': p } as CSSProperties}
              className="roadmap-phase group min-w-0 cursor-pointer text-left"
            >
              <span className="mb-2 flex items-baseline gap-2 text-sm">
                <span className="font-display text-xl text-accent">{p + 1}</span>
                <span className="truncate font-semibold">{phase.name}</span>
              </span>
              <span className="glass-track relative block h-4 overflow-hidden rounded-full">
                <span className="phase-fill absolute inset-y-0 left-0 rounded-full bg-accent" style={{ width: `${share * 100}%` }} />
              </span>
              <span className="mt-2 block text-xs text-muted">
                {label}, {built} of {phase.weeks.length} weeks
              </span>
            </button>
          )
        })}
      </div>

      <div id={panel} className="glass-drawer" data-open={open !== null} role="region" aria-label="What the phase covers">
        <div className="overflow-hidden">
          {open !== null && (
            <div className="glass mt-6 rounded-2xl p-6 sm:p-8">
              <div className="flex flex-wrap items-baseline justify-between gap-3">
                <h3 className="text-2xl font-semibold tracking-tight">
                  Phase {open + 1}: {PHASES[open].name}
                </h3>
                <span className="text-sm text-muted">
                  Weeks {first(open) + 1} to {first(open) + PHASES[open].weeks.length}
                </span>
              </div>
              <p className="mt-2 max-w-[60ch] text-muted">{PHASES[open].summary}</p>
              <p className="mt-3 font-mono text-[0.8125rem]">{PHASES[open].goal}</p>
              <ol className="mt-6 grid gap-x-10 gap-y-4 sm:grid-cols-2">
                {PHASES[open].weeks.map(([title, text], w) => {
                  const done = first(open) + w < WEEKS_BUILT
                  return (
                    <li key={title} className="flex gap-3">
                      <span aria-hidden className={`mt-1.5 size-2.5 shrink-0 rounded-full ${done ? 'bg-accent' : 'border border-muted'}`} />
                      <span>
                        <span className="font-semibold">
                          Week {first(open) + w + 1}: {title}
                        </span>
                        <span className="sr-only">{done ? ' (built)' : ' (planned)'}</span>
                        <span className="block text-sm text-muted">{text}</span>
                      </span>
                    </li>
                  )
                })}
              </ol>
              <button type="button" onClick={() => setOpen(null)} className="mt-6 cursor-pointer text-sm font-semibold text-accent underline underline-offset-4">
                Close
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
