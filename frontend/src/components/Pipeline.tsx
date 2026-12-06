import { useEffect, useRef, useState } from 'react'

const STAGES = [
  {
    name: 'You ask',
    summary: 'Your file stays where it is.',
    points: ['Stays here: the file itself and every query.', 'Sent to the model provider: your question, the columns’ names, types and null rates, and up to 20 rows of the result.', 'Loading a file sends nothing.'],
  },
  {
    name: 'A tool is chosen',
    summary: 'The model picks the tool. It never writes the code.',
    points: ['It chooses from a fixed catalogue, so every answer traces to a named tool and its query.', 'Eight for analysis, such as run_sql_query, describe_dataset and compute_correlation.', 'More for cleaning, tests, regression and model comparison.'],
  },
  {
    name: 'A rule picks the method',
    summary: 'Which test fits is not the model’s call.',
    points: ['Normality: Shapiro-Wilk under 5,000 rows, D’Agostino-Pearson above.', 'Correlation: Pearson if both columns look normal, otherwise Spearman.', 'Two groups: t-test if normal with equal variance, otherwise Mann-Whitney U.', 'Any significance claim shows p-value, effect size and sample size.'],
  },
  {
    name: 'It runs on your computer',
    summary: 'DuckDB runs each query where your file is.',
    points: ['Queries run on Prism’s own typed reading of the file.', 'Database connections are read-only.', 'Uploaded files are kept in a .prism folder next to the app, and nowhere else.'],
  },
  {
    name: 'It is checked again',
    summary: 'The figures are not taken on trust.',
    points: ['Analysis figures are recomputed by a second piece of code, and the answer says whether they match.', 'A SQL answer gets a structural check, and says that is all it is.', 'Every answer shows the finding, the method, the code and the validation.'],
  },
]

const STEP_MS = 5000
const dim = '[--dot:color-mix(in_oklab,var(--muted)_55%,transparent)]'

// A question followed through Prism as five panels. The lit one moves on by itself while the section is
// on screen and points at the next; pointing at a panel holds it, and a click keeps it.
export function Pipeline() {
  const [active, setActive] = useState(0)
  const [auto, setAuto] = useState(() => !matchMedia('(prefers-reduced-motion: reduce)').matches)
  const [visible, setVisible] = useState(false)
  const [hover, setHover] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const last = STAGES.length - 1

  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { threshold: 0.4 })
    observer.observe(root.current!)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    if (!auto || !visible || hover) return
    const timer = setInterval(() => setActive((a) => (a + 1) % STAGES.length), STEP_MS)
    return () => clearInterval(timer)
  }, [auto, visible, hover])

  const choose = (i: number) => {
    setActive(i)
    setAuto(false)
  }

  return (
    <div ref={root} onPointerEnter={() => setHover(true)} onPointerLeave={() => setHover(false)}>
      <ol id="stage-list" className="grid gap-6 lg:grid-cols-5 lg:gap-x-9">
        {STAGES.map((stage, i) => {
          const on = i === active
          return (
            <li key={stage.name} className="relative" onPointerEnter={(event) => event.pointerType === 'mouse' && setActive(i)}>
              <div className={`h-full rounded-2xl p-5 transition-[translate] duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none ${on ? 'stage-lit glass-panel -translate-y-1.5' : 'border border-line bg-soft/60'}`}>
                <h3>
                  <button type="button" aria-expanded={on} onClick={() => choose(i)} onFocus={() => setActive(i)} className={`w-full cursor-pointer text-left font-display text-xl leading-tight transition-colors focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent ${on ? 'text-ink' : 'text-muted'}`}>
                    {stage.name}
                  </button>
                </h3>
                <div className={`${on ? 'block' : 'hidden'} lg:block`}>
                  <p className={`mt-3 text-sm leading-relaxed ${on ? 'text-ink' : 'text-muted'}`}>{stage.summary}</p>
                  <ul className="mt-3">
                    {stage.points.map((point) => (
                      <li key={point} className={`border-t border-line py-2.5 text-sm leading-relaxed ${on ? 'text-ink' : 'text-muted'}`}>
                        {point}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
              {i < last && (
                <>
                  <span aria-hidden className="absolute top-9 -right-9 hidden h-3 w-9 items-center lg:flex">
                    <span className={`dots-h w-full ${on ? 'dots-fast [--dot:var(--accent)]' : dim}`} />
                    <svg viewBox="0 0 12 12" className={`absolute -right-0.5 size-3 ${on ? 'stage-point text-accent' : 'text-muted/60'}`}>
                      <path d="M3 1l6 5-6 5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  </span>
                  <svg aria-hidden viewBox="0 0 12 12" className={`absolute -bottom-[1.1rem] left-1/2 size-3 -translate-x-1/2 lg:hidden ${on ? 'text-accent' : 'text-muted/60'}`}>
                    <path d="M1 3l5 6 5-6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </>
              )}
            </li>
          )
        })}
      </ol>
    </div>
  )
}
