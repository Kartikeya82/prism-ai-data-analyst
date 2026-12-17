import { useState } from 'react'
import { T, progress, upTo, type Clock } from '../demo'
import { RegionChart } from './RegionChart'
import { ShareDonut } from './ShareDonut'

const VIEWS = ['Chart', 'Table', 'SQL'] as const
const STEPS = ['Choosing the analysis', 'Running the query', 'Checking the result']

// The landing page's preview of the workspace: a scripted example that loops. It never calls the backend.
// `embedded` drops its own frame, for use inside the empty workspace's example.
export function Workspace({ clock, embedded = false }: { clock: Clock; embedded?: boolean }) {
  const Root = embedded ? 'div' : 'section'
  const { scene, ms, set } = clock
  const [picked, setPicked] = useState<(typeof VIEWS)[number] | null>(null)
  const answered = ms >= T.answer
  const auto = ms >= T.sql ? 'SQL' : ms >= T.table ? 'Table' : 'Chart'
  const view = picked ?? auto
  const sent = ms >= T.sent
  const headline = answered ? upTo(scene.headline, ms, T.answer, 22) : ''
  const counted = progress(ms, T.answer + 200, 1000)
  const sweep = progress(ms, T.answer + 100, 1300)

  return (
    <Root
      aria-label={embedded ? undefined : 'Results'}
      data-land-clip={embedded ? undefined : true}
      onPointerEnter={() => set(true)}
      onPointerLeave={() => set(false)}
      className={`@container min-w-0 ${embedded ? '' : 'rounded-xl border border-line bg-soft p-4 sm:p-6 lg:overflow-y-auto'}`}
    >
      <p className="min-h-5 text-sm text-muted">
        {sent ? (
          <>
            {scene.question}. <span className="font-semibold text-ink">Example, not a live answer.</span>
          </>
        ) : (
          <span className="font-semibold text-ink">Example, not a live answer.</span>
        )}
      </p>
      <div className="mt-2 min-h-[5.5rem] @lg:min-h-[6.5rem]">
        {answered ? (
          <h2 aria-label={scene.headline} className="max-w-[24ch] text-3xl leading-[1.1] font-bold tracking-tight @lg:text-4xl">
            <span aria-hidden>{headline}</span>
            {headline.length < scene.headline.length && <span aria-hidden className="demo-caret" />}
          </h2>
        ) : sent ? (
          <ol aria-label="Working" className="space-y-2 text-lg font-semibold">
            {STEPS.map((step, i) =>
              ms >= T.steps[i] ? (
                <li key={step} className="flex items-center gap-3">
                  {ms >= (T.steps[i + 1] ?? T.answer) ? (
                    <svg viewBox="0 0 16 16" className="size-5 text-pass" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden>
                      <path d="m3 8.5 3.500 3.500L13 4.500" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  ) : (
                    <span className="size-5 animate-spin rounded-full border-2 border-line border-t-accent" aria-hidden />
                  )}
                  {step}
                </li>
              ) : null,
            )}
          </ol>
        ) : (
          <p className="text-lg text-muted">Waiting for a question…</p>
        )}
      </div>

      <dl data-extra className="mt-5 grid gap-3 @sm:grid-cols-3">
        {scene.metrics.map((metric) => (
          <div key={metric.label} className="card flex flex-col p-4">
            <dt className="text-sm text-muted">{metric.label}</dt>
            <dd className="mt-auto pt-1 text-2xl font-bold tracking-tight tabular-nums">{answered ? metric.format(metric.value * counted) : '–'}</dd>
          </div>
        ))}
      </dl>

      <div className="mt-3 grid gap-3 xl:grid-cols-[minmax(0,1fr)_15rem]">
        <section className="card min-w-0 p-5" aria-labelledby="result-heading">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 id="result-heading" className="text-lg font-semibold">
              {scene.title}
            </h3>
            <div role="group" aria-label="Result view" className="flex gap-1 rounded-lg border border-line bg-soft p-1">
              {VIEWS.map((name) => (
                <button
                  key={name}
                  type="button"
                  aria-pressed={view === name}
                  onClick={() => setPicked(name)}
                  className="cursor-pointer rounded-md px-3 py-1.5 text-sm font-semibold transition-colors hover:text-accent aria-pressed:bg-accent aria-pressed:text-on-accent"
                >
                  {name}
                </button>
              ))}
            </div>
          </div>
          <div className="mt-10 min-h-64">
            {view === 'Chart' && <RegionChart scene={scene} grown={answered} />}
            {view === 'Table' && (
              <table className="w-full text-sm tabular-nums">
                <caption className="sr-only">{scene.title}</caption>
                <thead>
                  <tr className="border-b border-line text-left text-muted">
                    {scene.table.head.map((name, i) => (
                      <th key={name} scope="col" className={`py-2 font-semibold ${i ? 'text-right' : ''}`}>
                        {name}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {scene.table.rows.map(([first, ...rest]) => (
                    <tr key={first} className="border-b border-line hover:bg-soft">
                      <th scope="row" className="py-3 text-left font-medium">
                        {first}
                      </th>
                      {rest.map((cell, i) => (
                        <td key={i} className="py-3 text-right">
                          {cell}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {view === 'SQL' && (
              <pre tabIndex={0} className="overflow-x-auto rounded-lg bg-soft p-5 font-mono text-[0.8125rem] leading-loose">
                <code>{answered ? upTo(scene.sql, ms, picked ? 0 : T.sql, 12) || scene.sql : ''}</code>
              </pre>
            )}
          </div>
        </section>

        <ShareDonut scene={scene} sweep={answered ? sweep : 0} />
      </div>

      <div className="mt-3 grid gap-3 @lg:grid-cols-2">
        <section className="card p-5 transition-opacity duration-500" style={{ opacity: ms >= T.answer + 1400 ? 1 : 0.35 }}>
          <h3 className="font-semibold">Method</h3>
          <p className="mt-2 text-sm leading-relaxed text-muted">{scene.method}</p>
        </section>
        <section className="card p-5 transition-opacity duration-500" style={{ opacity: ms >= T.answer + 2200 ? 1 : 0.35 }}>
          <h3 className={`inline-flex items-center gap-2 rounded-md px-3 py-1 text-sm font-bold ${scene.recounted ? 'bg-pass-soft text-pass' : 'border border-line bg-soft'}`}>
            {scene.recounted && (
              <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden>
                <path d="m3 8.5 3.500 3.500L13 4.500" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            )}
            {scene.recounted ? 'Figures recounted (example)' : 'Not recounted (example)'}
          </h3>
          <p className="mt-2 text-sm leading-relaxed text-muted">{scene.recounted ? 'The totals were computed a second time and matched. That checks the figures, not the question.' : 'The query ran safely and returned rows. This kind of query is not recounted.'}</p>
        </section>
      </div>
    </Root>
  )
}
