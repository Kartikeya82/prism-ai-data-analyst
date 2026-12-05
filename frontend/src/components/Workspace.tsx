import { useState } from 'react'
import { QUESTION, REGIONS, SQL, TOTAL, millions, share } from '../example'
import { RegionChart } from './RegionChart'
import { ShareDonut } from './ShareDonut'

const VIEWS = ['Chart', 'Table', 'SQL'] as const
const rows = new Intl.NumberFormat('en-US')
const money = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2 })

export function Workspace() {
  const [view, setView] = useState<(typeof VIEWS)[number]>('Chart')
  const [top] = REGIONS
  const totalRows = REGIONS.reduce((sum, region) => sum + region.rows, 0)
  const metrics = [
    ['Total revenue', millions(TOTAL)],
    ['Rows analysed', rows.format(totalRows)],
    [`${top.name} share`, share(top.revenue)],
  ]

  return (
    <section aria-label="Results" data-land-clip className="min-w-0 rounded-xl border border-line bg-soft p-4 sm:p-6 lg:overflow-y-auto">
      <p className="text-sm text-muted">
        {QUESTION}. <span className="font-semibold text-ink">Example, not a live answer.</span>
      </p>
      <h2 data-land="finding" className="mt-2 max-w-[24ch] text-3xl leading-[1.1] font-bold tracking-tight sm:text-4xl">
        {top.name} leads with {millions(top.revenue)}, {share(top.revenue)} of {millions(TOTAL)} total
        revenue.
      </h2>

      <dl className="mt-5 grid gap-3 sm:grid-cols-3">
        {metrics.map(([label, value]) => (
          <div key={label} className="card p-4">
            <dt className="text-sm text-muted">{label}</dt>
            <dd className="mt-1 text-2xl font-bold tracking-tight tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>

      <div className="mt-3 grid gap-3 xl:grid-cols-[minmax(0,1fr)_15rem]">
      <section className="card min-w-0 p-5" aria-labelledby="result-heading">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 id="result-heading" className="text-lg font-semibold">
            Revenue by region
          </h3>
          <div role="group" aria-label="Result view" className="flex gap-1 rounded-lg border border-line bg-soft p-1">
            {VIEWS.map((name) => (
              <button
                key={name}
                type="button"
                data-land={name === 'SQL' ? 'query' : undefined}
                aria-pressed={view === name}
                onClick={() => setView(name)}
                className="cursor-pointer rounded-md px-3 py-1.5 text-sm font-semibold hover:text-accent aria-pressed:bg-accent aria-pressed:text-on-accent"
              >
                {name}
              </button>
            ))}
          </div>
        </div>
        <div className="mt-10 min-h-64">
          {view === 'Chart' && <RegionChart />}
          {view === 'Table' && (
            <table className="w-full text-sm tabular-nums">
              <caption className="sr-only">Rows and revenue by region</caption>
              <thead>
                <tr className="border-b border-line text-left text-muted">
                  <th scope="col" className="py-2 font-semibold">Region</th>
                  <th scope="col" className="py-2 text-right font-semibold">Rows</th>
                  <th scope="col" className="py-2 text-right font-semibold">Revenue</th>
                </tr>
              </thead>
              <tbody>
                {REGIONS.map((region) => (
                  <tr key={region.name} className="border-b border-line hover:bg-soft">
                    <th scope="row" className="py-3 text-left font-medium">{region.name}</th>
                    <td className="py-3 text-right">{rows.format(region.rows)}</td>
                    <td className="py-3 text-right">{money.format(region.revenue)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {view === 'SQL' && (
            <pre tabIndex={0} className="overflow-x-auto rounded-lg bg-soft p-5 font-mono text-[0.8125rem] leading-loose">
              <code>{SQL}</code>
            </pre>
          )}
        </div>
      </section>

        <ShareDonut />
      </div>

      <div className="mt-3 grid gap-3 md:grid-cols-2">
        <section data-land="method" className="card p-5">
          <h3 className="font-semibold">Method</h3>
          <p className="mt-2 text-sm leading-relaxed text-muted">
            I ran a SQL GROUP BY query using DuckDB directly on your local file. This example
            includes the file's 500 duplicate rows.
          </p>
        </section>
        <section data-land="check" className="card p-5">
          <h3 className="inline-flex items-center gap-2 rounded-md bg-pass-soft px-3 py-1 text-sm font-bold text-pass">
            <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden>
              <path d="m3 8.5 3.500 3.500L13 4.500" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            Query check passed (example)
          </h3>
          <p className="mt-2 text-sm leading-relaxed text-muted">
            A pass means a safe query returned results. It is not an independent verification.
          </p>
        </section>
      </div>
    </section>
  )
}
