import { lazy, Suspense, useState } from 'react'
import { postJson } from '../api'
import { AnswerTable, type Table } from './AnswerTable'
import type { Chart } from './ChartPanel'

const ChartPanel = lazy(() => import('./ChartPanel'))

export type Section = { title: string; meaning?: string; status: 'pass' | 'warn' | 'fail'; tables: Table[]; charts: Chart[] }

const BADGE = { pass: 'Figures checked', warn: 'Nothing to check', fail: 'Check failed' }

// The full exploration, one card per section.
export function ReportView({ sections, scope, reportUrl }: { sections: Section[]; scope: string; reportUrl?: string }) {
  const [summary, setSummary] = useState<{ summary: string; label: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  const write = async () => {
    setBusy(true)
    setProblem(null)
    try {
      setSummary(await postJson(`${reportUrl}/summary`, {}))
    } catch (failure) {
      setProblem((failure as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-5">
      {reportUrl && (
        <div className="card p-5">
          <h3 className="font-semibold">In plain English</h3>
          {summary ? (
            <>
              <p className="mt-2 leading-relaxed">{summary.summary}</p>
              <p className="mt-2 text-sm text-muted">{summary.label} It is included when you download the report.</p>
            </>
          ) : (
            <>
              <p className="mt-2 text-sm text-muted">The notes under each section are written by rule from the checked figures. A model can also reword them as one short summary for a presentation; it sees those notes, not your data.</p>
              <button type="button" disabled={busy} onClick={write} className="mt-3 min-h-11 cursor-pointer rounded-lg border border-line bg-soft px-4 py-2 font-semibold hover:border-accent disabled:cursor-wait disabled:text-muted">
                {busy ? 'Writing…' : 'Write a plain-English summary'}
              </button>
            </>
          )}
          {problem && <p role="alert" className="mt-2 text-sm">{problem}</p>}
        </div>
      )}
      {sections.map((section, s) => (
        <section key={section.title} className="mt-6" aria-labelledby={`${scope}-section-${s}`}>
          <h3 id={`${scope}-section-${s}`} className="flex flex-wrap items-center gap-3 text-xl font-bold tracking-tight">
            {section.title}
            <span className={`rounded-md px-3 py-1 text-sm ${section.status === 'pass' ? 'bg-pass-soft text-pass' : 'border border-line bg-soft'}`}>{BADGE[section.status]}</span>
          </h3>
          {section.meaning && (
            <p className="mt-2 max-w-prose leading-relaxed">
              <span className="font-semibold">What this means. </span>
              {section.meaning}
            </p>
          )}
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
