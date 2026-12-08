import { useEffect, useRef, useState, type ReactNode } from 'react'

const TOOLS = [
  ['run_sql_query', 'Run a SQL query on a dataset.'],
  ['run_full_eda', 'A full exploratory report on the dataset.'],
  ['describe_dataset', 'Descriptive statistics per column.'],
  ['detect_outliers', 'Find outliers in numeric columns.'],
  ['compute_correlation', 'Correlation between two columns.'],
  ['compute_correlation_matrix', 'Correlation between all numeric columns.'],
  ['analyse_distribution', 'Shape of one numeric column.'],
  ['analyse_categorical', 'Value counts for categorical columns.'],
]

const RULES = [
  ['Normality test', [['n under 5,000', 'Shapiro-Wilk'], ['n 5,000 or more', 'D’Agostino-Pearson']]],
  ['Correlation', [['both columns roughly normal', 'Pearson'], ['otherwise', 'Spearman']]],
  ['Two groups', [['normal, equal variance', 't-test'], ['otherwise', 'Mann-Whitney U']]],
] as const

const LEDGER = [
  ['Stays on your machine', ['The file itself', 'Every query, run locally']],
  ['Sent to the model provider', ['Your question, with column names, types, row count and null rates, capped at 2,000 characters', 'Up to 20 rows of the result, to word the finding']],
] as const

const rows = 'border-t border-line py-2.5 leading-relaxed'
const List = ({ items }: { items: string[] }) => (
  <ul>
    {items.map((item) => (
      <li key={item} className={rows}>
        {item}
      </li>
    ))}
  </ul>
)

const STAGES: { name: string; summary: string; points: string[]; lead: string; detail: ReactNode }[] = [
  {
    name: 'You ask',
    summary: 'Your file stays where it is.',
    points: ['Stays here: the file itself and every query.', 'Sent to the model provider: your question, the columns’ names, types and null rates, and up to 20 rows of the result.', 'Loading a file sends nothing.'],
    lead: 'You ask in plain language. Prism reads your file on your own computer, and sends the model only what it needs to understand the question and to word the answer.',
    detail: (
      <div className="grid gap-8 sm:grid-cols-2">
        {LEDGER.map(([title, items]) => (
          <div key={title}>
            <h4 className="font-display text-xl">{title}</h4>
            <List items={[...items]} />
          </div>
        ))}
      </div>
    ),
  },
  {
    name: 'A tool is chosen',
    summary: 'The model picks a tested tool. It writes no Python.',
    points: ['It chooses from a fixed catalogue, so every answer traces to a named tool and its query.', 'Eight for analysis, such as run_sql_query, describe_dataset and compute_correlation.', 'More for cleaning, tests, regression, classifiers, clustering and model comparison.'],
    lead: 'The model’s only job is to read the question and pick one tool from a fixed list, with its arguments. It writes no Python. For totals and filters it writes one read-only SQL query, checked before it runs, so every answer traces to a named tool or query. Common questions are matched by written patterns, and then no model is called at all.',
    detail: (
      <>
        <ul className="grid gap-x-8 sm:grid-cols-2">
          {TOOLS.map(([name, description]) => (
            <li key={name} className="border-t border-line py-2.5">
              <code className="font-mono text-sm font-medium break-all">{name}</code>
              <span className="block text-sm opacity-80">{description}</span>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-sm opacity-80">There are more for cleaning, hypothesis tests, regression, classifiers, clustering and model comparison.</p>
      </>
    ),
  },
  {
    name: 'A rule picks the method',
    summary: 'Which test fits is not the model’s call.',
    points: ['Normality: Shapiro-Wilk under 5,000 rows, D’Agostino-Pearson above.', 'Correlation: Pearson if both columns look normal, otherwise Spearman.', 'Two groups: t-test if normal with equal variance, otherwise Mann-Whitney U.', 'Any significance claim shows p-value, effect size and sample size.'],
    lead: 'Which statistical method fits is decided by written rules that look at the column types and run the assumption checks first. The model is never asked to choose a test, and any significance claim comes with its p-value, effect size and sample size.',
    detail: (
      <dl className="grid gap-6 sm:grid-cols-3">
        {RULES.map(([group, rule]) => (
          <div key={group} className="border-t border-line pt-3">
            <dt className="font-semibold">{group}</dt>
            {rule.map(([condition, method]) => (
              <dd key={method} className="mt-3">
                <span className="block font-mono text-[0.8125rem] opacity-80">{condition}</span>
                <span className="mt-0.5 flex items-center gap-2 font-semibold">
                  <span className="h-px w-5 bg-accent" aria-hidden />
                  {method}
                </span>
              </dd>
            ))}
          </div>
        ))}
      </dl>
    ),
  },
  {
    name: 'It runs on your computer',
    summary: 'DuckDB runs each query where your file is.',
    points: ['Queries run on Prism’s own typed reading of the file.', 'Database connections are read-only.', 'Uploaded files are kept in a .prism folder next to the app, and nowhere else.'],
    lead: 'The chosen tool runs on your own machine. A SQL question goes to DuckDB, which reads Prism’s own typed copy of your file, and a connected database is only ever read, never written.',
    detail: <List items={['Queries run on your own computer, on Prism’s own typed reading of the file.', 'Database connections are read-only.', 'Uploaded files are kept in a .prism folder next to the app, and nowhere else.']} />,
  },
  {
    name: 'It is checked again',
    summary: 'The figures are not taken on trust.',
    points: ['Analysis figures are recomputed by a second piece of code, and the answer says whether they match.', 'Simple SQL totals are recounted; other queries say they were not.', 'Every answer shows the finding, the method, the code and the validation.'],
    lead: 'Before an answer is shown, a second and independent piece of code recomputes its figures. The answer carries a validation badge that says exactly what was checked, including when nothing was recounted.',
    detail: <List items={['The analysis tools’ figures are recomputed independently, and the answer says whether they match.', 'Simple sums, averages and counts from SQL are recounted with pandas; other queries are marked “Not recounted”.', 'Every answer shows four parts: the finding, the method, the code and the validation.']} />,
  },
]

const STEP_MS = 5000

// A question followed through Prism as five panels. The lit one moves on by itself while the section is on
// screen and sends a pulse along the dotted line to the next. Pointing at a panel lifts its full account
// into the middle; a click keeps it open.
export function Pipeline() {
  const [lit, setLit] = useState({ active: 0, prev: -1 }) // the lit panel, and the one the light came from
  const { active, prev } = lit
  const go = (i: number) => setLit((s) => (s.active === i ? s : { active: i, prev: s.active }))
  const [auto, setAuto] = useState(() => !matchMedia('(prefers-reduced-motion: reduce)').matches)
  const [visible, setVisible] = useState(false)
  const [hover, setHover] = useState(false)
  const [shown, setShown] = useState<number | null>(null)
  const [pinned, setPinned] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const last = STAGES.length - 1

  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { threshold: 0.4 })
    observer.observe(root.current!)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    if (!auto || !visible || hover || shown !== null) return
    const timer = setInterval(() => setLit((s) => ({ active: (s.active + 1) % STAGES.length, prev: s.active })), STEP_MS)
    return () => clearInterval(timer)
  }, [auto, visible, hover, shown])

  useEffect(() => {
    if (!pinned) return
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) {
        setPinned(false)
        setShown(null)
      }
    }
    document.addEventListener('pointerdown', outside)
    return () => document.removeEventListener('pointerdown', outside)
  }, [pinned])

  const peek = (i: number) => {
    go(i)
    setShown(i)
  }
  const close = () => {
    setPinned(false)
    setShown(null)
  }
  const stage = shown === null ? null : STAGES[shown]

  return (
    <div
      ref={root}
      className="relative"
      onPointerEnter={() => setHover(true)}
      onPointerLeave={() => {
        setHover(false)
        if (!pinned) setShown(null)
      }}
      onKeyDown={(event) => event.key === 'Escape' && close()}
      onBlur={(event) => !root.current?.contains(event.relatedTarget as Node) && !pinned && setShown(null)}
    >
      <ol id="stage-list" className={`grid gap-8 transition-opacity duration-500 motion-reduce:transition-none lg:grid-cols-5 lg:gap-x-12 ${stage ? 'lg:opacity-35' : ''}`}>
        {STAGES.map((item, i) => {
          const on = i === active
          return (
            <li key={item.name} data-on={on || undefined} className="relative" onPointerEnter={(event) => event.pointerType === 'mouse' && peek(i)}>
              <div className="stage-card h-full p-5">
                <h3>
                  <button
                    type="button"
                    aria-expanded={on}
                    onClick={() => {
                      setAuto(false)
                      peek(i)
                      setPinned(true)
                    }}
                    onFocus={() => peek(i)}
                    className="w-full cursor-pointer text-left font-display text-xl leading-tight focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent"
                  >
                    {item.name}
                  </button>
                </h3>
                <div className={`${on ? 'block' : 'hidden'} lg:block`}>
                  <p className="mt-3 text-sm leading-relaxed text-ink">{item.summary}</p>
                  <ul className="mt-3">
                    {item.points.map((point) => (
                      <li key={point} className="border-t border-line py-2.5 text-sm leading-relaxed text-ink/80">
                        {point}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
              {i < last && (
                <>
                  <span aria-hidden data-pulse={(prev === i && active === i + 1) || undefined} className="link absolute top-1/2 -right-10 z-10 -translate-y-1/2 hidden size-8 place-items-center lg:grid">
                    <span className="link-ring absolute inset-0 rounded-full border border-accent opacity-0" />
                    <span className={`grid size-8 place-items-center rounded-full border bg-card transition-colors duration-500 ${on ? 'border-accent text-accent' : 'border-line text-muted'}`}>
                      <svg viewBox="0 0 16 16" className="link-arrow size-4" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
                        <path d="M3 8h10M9 4l4 4-4 4" />
                      </svg>
                    </span>
                  </span>
                  <span aria-hidden className={`absolute -bottom-[1.875rem] left-1/2 z-10 grid size-7 -translate-x-1/2 place-items-center rounded-full border bg-card transition-colors duration-500 lg:hidden ${on ? 'border-accent text-accent' : 'border-line text-muted'}`}>
                    <svg viewBox="0 0 16 16" className="size-3.5 rotate-90" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M3 8h10M9 4l4 4-4 4" />
                    </svg>
                  </span>
                </>
              )}
            </li>
          )
        })}
      </ol>

      {stage && (
        <div className={`peek-in absolute top-1/2 left-1/2 z-20 hidden w-[min(46rem,94%)] -translate-x-1/2 -translate-y-1/2 rounded-3xl bg-page/90 lg:block ${pinned ? '' : 'pointer-events-none'}`}>
          <div role={pinned ? 'dialog' : undefined} aria-label={pinned ? stage.name : undefined} className="glass-panel rounded-3xl p-7 sm:p-9">
            <div key={shown} className="panel-swap text-ink">
              <h3 className="font-display text-[clamp(1.75rem,1.4rem+1vw,2.5rem)] leading-tight">{stage.name}</h3>
              <p className="mt-3 max-w-[62ch] leading-relaxed">{stage.lead}</p>
              <div className="mt-6">{stage.detail}</div>
            </div>
            {pinned && (
              <button type="button" onClick={close} aria-label="Close" className="absolute top-4 right-4 grid size-10 cursor-pointer place-items-center rounded-full border border-line bg-card/60 hover:border-accent focus-visible:outline-2 focus-visible:outline-accent">
                <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
                  <path d="M4 4l8 8M12 4l-8 8" strokeLinecap="round" />
                </svg>
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
