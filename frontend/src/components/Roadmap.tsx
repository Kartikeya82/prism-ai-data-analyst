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

// Where each phase ends, in weeks from the start of the plan: the bar lights up to here.
export const phaseEnd = (p: number) => DETAILS.slice(0, p + 1).reduce((sum, phase) => sum + phase.weeks.length, 0)

// The details of the phase under the pointer, in a glass panel. Its space is always reserved,
// so the page does not move when the pointer does.
export function PhasePanel({ phase, built }: { phase: number | null; built: number }) {
  const detail = phase === null ? null : DETAILS[phase]
  const start = phase === null ? 0 : phaseEnd(phase) - DETAILS[phase].weeks.length
  return (
    <div aria-live="polite" className="glass-panel h-full min-h-[26rem] rounded-3xl p-6 sm:p-8">
      {detail === null || phase === null ? (
        <p className="flex h-full min-h-[20rem] items-center justify-center text-center text-muted">
          Point at a phase to see what it covers. {built} of {DETAILS.reduce((sum, d) => sum + d.weeks.length, 0)} weeks are built.
        </p>
      ) : (
        <div key={phase} className="panel-swap">
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h3 className="text-2xl font-semibold tracking-tight">
              Phase {phase + 1}: {detail.name}
            </h3>
            <span className="text-sm text-muted">
              Weeks {start + 1} to {phaseEnd(phase)}
            </span>
          </div>
          <p className="mt-2 max-w-[60ch] text-muted">{detail.summary}</p>
          <p className="mt-3 font-mono text-[0.8125rem]">{detail.goal}</p>
          <ol className="mt-5 grid gap-x-10 gap-y-3 sm:grid-cols-2">
            {detail.weeks.map(([title, text], w) => {
              const done = start + w < built
              return (
                <li key={title} className="flex gap-3">
                  <span aria-hidden className={`mt-1.5 size-2.5 shrink-0 rounded-full ${done ? 'bg-accent' : 'border border-muted'}`} />
                  <span>
                    <span className="font-semibold">
                      Week {start + w + 1}: {title}
                    </span>
                    <span className="sr-only">{done ? ' (built)' : ' (planned)'}</span>
                    <span className="block text-sm text-muted">{text}</span>
                  </span>
                </li>
              )
            })}
          </ol>
        </div>
      )}
    </div>
  )
}
