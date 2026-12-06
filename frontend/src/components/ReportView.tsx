import { lazy, Suspense } from 'react'
import { AnswerTable, type Table } from './AnswerTable'
import type { Chart } from './ChartPanel'

const ChartPanel = lazy(() => import('./ChartPanel'))

export type Section = { title: string; status: 'pass' | 'warn' | 'fail'; tables: Table[]; charts: Chart[] }

const BADGE = { pass: 'Figures checked', warn: 'Nothing to check', fail: 'Check failed' }

// The full exploration, one card per section, with a link to the same report as a single file.
export function ReportView({ sections, url, scope }: { sections: Section[]; url?: string; scope: string }) {
  return (
    <div className="mt-5">
      {url && (
        <a href={url} download="prism-eda-report.html" className="cta inline-flex min-h-11 items-center rounded-lg border border-line bg-card px-4 text-sm font-semibold">
          Download the report (one HTML file)
        </a>
      )}
      {sections.map((section, s) => (
        <section key={section.title} className="mt-6" aria-labelledby={`${scope}-section-${s}`}>
          <h3 id={`${scope}-section-${s}`} className="flex flex-wrap items-center gap-3 text-xl font-bold tracking-tight">
            {section.title}
            <span className={`rounded-md px-3 py-1 text-sm ${section.status === 'pass' ? 'bg-pass-soft text-pass' : 'border border-line bg-soft'}`}>{BADGE[section.status]}</span>
          </h3>
          {section.tables.map((table, t) => (
            <AnswerTable key={t} table={table} id={`${scope}-${s}-${t}`} />
          ))}
          {section.charts.length > 0 && (
            <Suspense fallback={<p className="mt-3 text-sm text-muted">Drawing the charts…</p>}>
              <ChartPanel charts={section.charts} />
            </Suspense>
          )}
        </section>
      ))}
    </div>
  )
}
