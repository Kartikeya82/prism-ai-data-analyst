import { useState, type CSSProperties, type PointerEvent, type ReactNode } from 'react'
import { QUESTION, REGIONS, SQL, TOTAL, millions, share } from '../example'
import { Pyramid } from './Pyramid'

const [top] = REGIONS

// One face of the pyramid per output, in the same order.
const OUTPUTS: { name: string; text: string; code?: boolean; detail: ReactNode }[] = [
  {
    name: 'Finding',
    text: `${top.name} leads with ${millions(top.revenue)}, ${share(top.revenue)} of ${millions(TOTAL)} total revenue.`,
    detail: (
      <ul className="grid gap-1 text-xs">
        {REGIONS.map((region) => (
          <li key={region.name} className="grid grid-cols-[3rem_1fr_6.5rem] items-center gap-3">
            <span className="text-ink">{region.name}</span>
            <span
              className="bar h-2 origin-left rounded-full"
              style={{ width: `${(region.revenue / top.revenue) * 100}%`, background: region.color }}
            />
            <span className="text-right font-mono">
              {millions(region.revenue)} · {share(region.revenue)}
            </span>
          </li>
        ))}
      </ul>
    ),
  },
  {
    name: 'Method',
    text: 'A SQL GROUP BY, run by DuckDB on the local file.',
    detail: (
      <p className="text-sm leading-relaxed">
        The 50,000 rows are grouped by region and their revenue is summed, giving one row per region.
        DuckDB runs the query on the file on your machine.
      </p>
    ),
  },
  {
    name: 'Query',
    text: SQL.replace(/\n/g, ' '),
    code: true,
    detail: <pre className="font-mono text-xs leading-[1.125rem] whitespace-pre-wrap text-ink">{SQL}</pre>,
  },
  {
    name: 'Check',
    text: 'The totals are computed a second time.',
    detail: (
      <ul className="grid gap-1.5 text-sm">
        <li>
          <strong className="font-semibold text-pass">Done:</strong> the counts and sums are recomputed
          with pandas and compared.
        </li>
        <li>
          <strong className="font-semibold text-ink">Not done:</strong> checking that the query asks the
          right thing. Only simple sums, averages and counts are recounted.
        </li>
      </ul>
    ),
  },
]

export function PrismSplit() {
  const [active, setActive] = useState<number | null>(null)

  // The open output gets a taller row, and each ray ends at the middle of its row.
  const weights = OUTPUTS.map((_, i) => (i === active ? 2.5 : 1))
  const total = weights.reduce((sum, weight) => sum + weight, 0)
  const rayEnds = weights.map((weight, i) => (400 * (weights.slice(0, i).reduce((sum, w) => sum + w, 0) + weight / 2)) / total)

  const open = (i: number) => ({
    onPointerEnter: (event: PointerEvent) => event.pointerType === 'mouse' && setActive(i),
    onClick: () => setActive(i),
    'data-on': active === i || undefined,
  })

  return (
    <figure
      data-active={active ?? undefined}
      onPointerLeave={(event) => event.pointerType === 'mouse' && setActive(null)}
      onKeyDown={(event) => event.key === 'Escape' && setActive(null)}
    >
      <div className="lg:grid lg:grid-cols-12">
        <div className="relative flex flex-col items-center gap-3 lg:col-span-6 lg:block">
          <svg viewBox="0 0 300 400" preserveAspectRatio="none" className="beam absolute inset-y-0 left-0 hidden h-full w-1/2 overflow-visible lg:block" fill="none" aria-hidden>
            <path d="M0 200H300" stroke="var(--ink)" strokeOpacity="0.65" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
          </svg>
          <svg viewBox="300 0 300 400" preserveAspectRatio="none" className="rays pointer-events-none absolute inset-y-0 right-0 hidden h-full w-1/2 overflow-visible lg:block" fill="none" aria-hidden>
            {rayEnds.map((y, i) => {
              const d = `M300 200C420 200 480 ${y} 600 ${y}`
              const shape = { d, style: { d: `path("${d}")` } as CSSProperties, vectorEffect: 'non-scaling-stroke' }
              return (
                <g key={i} className="ray cursor-pointer" stroke={`var(--series-${i + 1})`} {...open(i)}>
                  <path {...shape} className="halo" strokeWidth="10" strokeOpacity="0.18" pointerEvents="stroke" />
                  <path {...shape} className="core" strokeWidth="2" />
                </g>
              )
            })}
          </svg>
          <p className="beam order-1 font-mono text-sm lg:absolute lg:bottom-[calc(50%+0.75rem)] lg:left-0 lg:max-w-[13rem]">
            {QUESTION}
          </p>
          <span className="beam order-2 h-8 w-px bg-ink/50 lg:hidden" aria-hidden />
          <div className="order-3 grid place-items-center lg:absolute lg:top-1/2 lg:left-1/2 lg:-translate-1/2">
            <div className="glow pointer-events-none absolute size-[22rem] max-w-[90vw] rounded-full" aria-hidden />
            <Pyramid active={active} onPick={setActive} />
          </div>
        </div>
        <dl
          className="outputs mt-8 grid gap-3 lg:col-span-6 lg:mt-0 lg:h-[22rem] lg:[grid-template-rows:var(--rows)] lg:gap-0"
          style={{ '--rows': weights.map((weight) => `minmax(0, ${weight}fr)`).join(' ') } as CSSProperties}
        >
          {OUTPUTS.map((output, i) => (
            <div
              key={output.name}
              className="output relative flex min-h-11 flex-col justify-center overflow-hidden rounded-lg py-1 pr-4 pl-5 data-on:bg-card lg:py-0"
              style={{ '--i': i } as CSSProperties}
              {...open(i)}
            >
              <dt className="text-lg font-semibold">
                <button
                  type="button"
                  aria-pressed={active === i}
                  onFocus={() => setActive(i)}
                  className="flex cursor-pointer items-center gap-2.5 outline-none after:absolute after:inset-0 after:rounded-lg focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-accent"
                >
                  <span className="swatch size-2 rounded-full" style={{ background: `var(--series-${i + 1})` }} />
                  {output.name}
                </button>
              </dt>
              {/* Stays mounted and keeps `typed` while open, so that animation does not replay. */}
              <dd
                className={`${output.code ? 'typed font-mono text-[0.8125rem]' : ''} ${
                  active === i
                    ? 'sr-only'
                    : `mt-1.5 max-w-[48ch] text-muted ${active === null ? (output.code ? 'line-clamp-2' : '') : 'line-clamp-1'}`
                }`}
              >
                {output.text}
              </dd>
              {active === i && <dd className="detail mt-2 text-muted">{output.detail}</dd>}
            </div>
          ))}
        </dl>
      </div>
      <figcaption className="mt-8 text-sm text-muted">
        Point at, tap or tab to a part to unfold the pyramid. An example computed from the demo file;
        Ask your own questions in the workspace.
      </figcaption>
    </figure>
  )
}
