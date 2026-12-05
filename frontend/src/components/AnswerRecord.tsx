import type { ReactNode } from 'react'
import { Seal } from './Seal'

// Computed from data/retail_sales.csv. Shown to review the layout; nothing here is live.
const ROWS = [
  { region: 'West', orders: 12539, revenue: 22581340.58 },
  { region: 'East', orders: 12402, revenue: 18308802.19 },
  { region: 'North', orders: 12545, revenue: 17128540.13 },
  { region: 'South', orders: 12514, revenue: 13361337.72 },
]

const QUERY = `SELECT region, COUNT(*) AS orders, SUM(revenue) AS revenue
FROM data
GROUP BY region
ORDER BY revenue DESC`

const money = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2 })
const count = new Intl.NumberFormat('en-US')
const largest = ROWS[0].revenue

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid gap-x-6 gap-y-2 border-t border-rule px-5 py-4 sm:grid-cols-[6.5rem_minmax(0,1fr)] sm:px-7">
      <dt className="text-sm font-semibold text-muted">{label}</dt>
      <dd className="min-w-0">{children}</dd>
    </div>
  )
}

function Sheet({ title, note, children }: { title: string; note: string; children: ReactNode }) {
  return (
    <article className="rounded-md border border-rule bg-sheet outline outline-1 outline-offset-3 outline-rule">
      <div className="flex flex-wrap items-baseline justify-between gap-2 px-5 py-4 sm:px-7">
        <h3 className="text-base font-bold">{title}</h3>
        <p className="text-sm text-muted">{note}</p>
      </div>
      <dl>{children}</dl>
    </article>
  )
}

export function BlankRecord() {
  return (
    <Sheet title="Every answer is recorded like this" note="Blank record">
      <Field label="Finding">
        <p className="text-sm">The result in one plain sentence, with its numbers.</p>
      </Field>
      <Field label="Method">
        <p className="text-sm">What was run on your file, and why that method.</p>
      </Field>
      <Field label="Query">
        <p className="text-sm">The exact code, ready to read or copy.</p>
      </Field>
      <Field label="Check">
        <div className="flex items-center gap-4">
          <Seal passed={false} />
          <p className="text-sm">Whether the check passed, and what that check covered.</p>
        </div>
      </Field>
    </Sheet>
  )
}

export function ExampleRecord() {
  return (
    <Sheet title="Show me total revenue by region" note="Example, not a live answer">
      <Field label="Finding">
        <p className="max-w-[60ch] text-lg leading-snug font-bold">
          West has the highest revenue, 22,581,340.58, which is 31.6% of the 71,380,020.62 total.
        </p>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-sm sm:min-w-[26rem] tabular-nums">
            <caption className="sr-only">Orders and revenue by region</caption>
            <thead>
              <tr className="border-b border-ink text-left">
                <th scope="col" className="py-2 font-semibold">Region</th>
                <th scope="col" className="py-2 text-right font-semibold">Rows</th>
                <th scope="col" className="py-2 text-right font-semibold">Revenue</th>
                <th scope="col" className="hidden w-1/4 py-2 pl-5 font-semibold sm:table-cell">Relative to West</th>
              </tr>
            </thead>
            <tbody>
              {ROWS.map((row) => (
                <tr key={row.region} className="border-b border-rule hover:bg-panel">
                  <th scope="row" className="py-2.5 text-left font-medium">{row.region}</th>
                  <td className="py-2.5 text-right">{count.format(row.orders)}</td>
                  <td className="py-2.5 text-right">{money.format(row.revenue)}</td>
                  <td className="hidden py-2.5 pl-5 sm:table-cell">
                    <div
                      className="h-2 bg-accent"
                      style={{ width: `${(row.revenue / largest) * 100}%` }}
                      role="img"
                      aria-label={`${Math.round((row.revenue / largest) * 100)}%`}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Field>
      <Field label="Method">
        <p className="max-w-[65ch] text-sm leading-relaxed text-muted">
          I ran a SQL GROUP BY query using DuckDB directly on your local file. This example uses the
          raw file, including its 500 duplicate rows.
        </p>
      </Field>
      <Field label="Query">
        <details>
          <summary className="cursor-pointer text-sm font-semibold text-accent">
            SQL, 4 lines
          </summary>
          <pre className="mt-3 overflow-x-auto rounded-md bg-panel p-4 font-mono text-[0.8125rem] leading-relaxed">
            <code>{QUERY}</code>
          </pre>
        </details>
      </Field>
      <Field label="Check">
        <div className="flex items-center gap-4 rounded-md bg-pass-tint p-3">
          <Seal passed />
          <div className="text-sm">
            <p className="font-bold text-pass">Passed (example)</p>
            <p className="mt-1">
              A pass means a safe query returned results. It is not an independent verification.
            </p>
          </div>
        </div>
      </Field>
    </Sheet>
  )
}
