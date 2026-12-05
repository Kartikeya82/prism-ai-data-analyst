import type { CSSProperties } from 'react'
import { QUESTION, REGIONS, SQL, TOTAL, millions, share } from '../example'

const [top] = REGIONS
const OUTPUTS = [
  { name: 'Finding', text: `${top.name} leads with ${millions(top.revenue)}, ${share(top.revenue)} of ${millions(TOTAL)} total revenue.` },
  { name: 'Method', text: 'A SQL GROUP BY, run by DuckDB on the local file.' },
  { name: 'Query', text: SQL.replace(/\n/g, ' '), code: true },
  { name: 'Check', text: 'The query ran safely and returned rows. An independent recount is planned for Phase 2.' },
]
const RAY_ENDS = [50, 150, 250, 350]

export function PrismSplit() {
  return (
    <figure>
      <div className="lg:grid lg:grid-cols-12">
        <div className="relative flex flex-col items-center gap-3 lg:col-span-6 lg:block">
          <svg viewBox="0 0 300 400" preserveAspectRatio="none" className="beam absolute inset-y-0 left-0 hidden h-full w-1/2 overflow-visible lg:block" fill="none" aria-hidden>
            <path d="M0 200H300" stroke="var(--ink)" strokeOpacity="0.65" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
          </svg>
          <svg viewBox="300 0 300 400" preserveAspectRatio="none" className="rays absolute inset-y-0 right-0 hidden h-full w-1/2 overflow-visible lg:block" fill="none" aria-hidden>
            {RAY_ENDS.map((y, i) => (
              <g key={y} stroke={`var(--series-${i + 1})`}>
                <path d={`M300 200C420 200 480 ${y} 600 ${y}`} strokeWidth="10" strokeOpacity="0.18" vectorEffect="non-scaling-stroke" />
                <path d={`M300 200C420 200 480 ${y} 600 ${y}`} strokeWidth="2" vectorEffect="non-scaling-stroke" />
              </g>
            ))}
          </svg>
          <p className="beam order-2 font-mono text-sm lg:absolute lg:bottom-[calc(50%+0.75rem)] lg:left-0 lg:max-w-[13rem]">
            {QUESTION}
          </p>
          <div className="order-1 grid place-items-center lg:absolute lg:top-1/2 lg:left-1/2 lg:-translate-1/2">
            <div className="glow absolute size-[22rem] max-w-[90vw] rounded-full" aria-hidden />
            <svg viewBox="0 0 100 100" className="prism relative size-20 lg:size-36" aria-hidden>
              <path d="M50 8 94 86H50Z" fill="var(--series-2)" fillOpacity="0.85" />
              <path d="M50 8 6 86h44Z" fill="var(--series-3)" fillOpacity="0.85" />
              <path d="M50 8 94 86H6Z" fill="none" stroke="var(--ink)" strokeOpacity="0.5" />
              <path d="M50 8v78" stroke="var(--ink)" strokeOpacity="0.35" />
            </svg>
          </div>
        </div>
        <dl className="mt-8 grid gap-6 lg:col-span-6 lg:mt-0 lg:h-[22rem] lg:grid-rows-4 lg:gap-0">
          {OUTPUTS.map((output, i) => (
            <div
              key={output.name}
              className="output flex flex-col justify-center border-l-2 pl-5 lg:border-l-0"
              style={{ '--i': i, borderColor: `var(--series-${i + 1})` } as CSSProperties}
            >
              <dt className="flex items-center gap-2.5 text-lg font-semibold">
                <span className="size-2 rounded-full" style={{ background: `var(--series-${i + 1})` }} />
                {output.name}
              </dt>
              <dd className={`mt-1.5 max-w-[48ch] text-muted ${output.code ? 'typed line-clamp-2 font-mono text-[0.8125rem]' : ''}`}>
                {output.text}
              </dd>
            </div>
          ))}
        </dl>
      </div>
      <figcaption className="mt-8 text-sm text-muted">
        An example computed from the demo file. Prism does not answer questions yet.
      </figcaption>
    </figure>
  )
}
