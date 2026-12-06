import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'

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

const list = 'border-t border-line py-4 leading-relaxed text-muted'

const STAGES: { name: string; summary: string; body: ReactNode }[] = [
  {
    name: 'You ask',
    summary: 'Your file stays where it is. Only what is listed here leaves the computer.',
    body: (
      <div className="grid gap-8 sm:grid-cols-2">
        {LEDGER.map(([title, items]) => (
          <div key={title}>
            <h4 className="font-display text-xl">{title}</h4>
            <ul className="mt-3">
              {items.map((item) => (
                <li key={item} className={list}>
                  {item}
                </li>
              ))}
            </ul>
          </div>
        ))}
        <p className="text-sm text-muted sm:col-span-2">Loading a file sends nothing. The provider is set in a settings file: Groq, Google Gemini or OpenRouter.</p>
      </div>
    ),
  },
  {
    name: 'A tool is chosen',
    summary: 'The model picks the tool. It never writes the code. It may only choose from a fixed catalogue, so an answer can be traced to a named tool and its query.',
    body: (
      <>
        <ul className="grid gap-x-8 sm:grid-cols-2">
          {TOOLS.map(([name, description]) => (
            <li key={name} className="border-t border-line py-3">
              <code className="font-mono text-sm font-medium break-all">{name}</code>
              <span className="mt-0.5 block text-sm text-muted">{description}</span>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-sm text-muted">There are more for cleaning, hypothesis tests, regression and model comparison.</p>
      </>
    ),
  },
  {
    name: 'A rule picks the method',
    summary: 'Which test fits your data is not the model’s call. Prism checks the data, follows written rules, and shows p-value, effect size and sample size with any significance claim.',
    body: (
      <dl className="grid gap-6 sm:grid-cols-3">
        {RULES.map(([group, rows]) => (
          <div key={group} className="border-t border-line pt-3">
            <dt className="font-semibold">{group}</dt>
            {rows.map(([condition, method]) => (
              <dd key={method} className="mt-3">
                <span className="block font-mono text-[0.8125rem] text-muted">{condition}</span>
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
    body: (
      <ul>
        {['Queries run on your own computer, on Prism’s own typed reading of the file.', 'Database connections are read-only.', 'Uploaded files are kept in a .prism folder next to the app, and nowhere else.'].map((item) => (
          <li key={item} className={list}>
            {item}
          </li>
        ))}
      </ul>
    ),
  },
  {
    name: 'It is checked again',
    summary: 'The figures are not taken on trust.',
    body: (
      <ul>
        {['The analysis tools’ figures are recomputed independently by a second piece of code, and the answer says whether they match.', 'A SQL answer gets a structural check, and says that this is all it is.', 'Every answer shows the finding, the method, the code and the validation.'].map((item) => (
          <li key={item} className={list}>
            {item}
          </li>
        ))}
      </ul>
    ),
  },
]

const STEP_MS = 6000

// A question followed through Prism, one stage at a time. It moves on by itself while it is on screen,
// and stops for good once someone picks a stage (or when the visitor prefers less motion).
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
  const onKeyDown = (event: KeyboardEvent) => {
    const to = { ArrowRight: Math.min(active + 1, last), ArrowLeft: Math.max(active - 1, 0), Home: 0, End: last }[event.key]
    if (to === undefined) return
    event.preventDefault()
    choose(to)
    document.getElementById(`stage-tab-${to}`)?.focus()
  }

  return (
    <div ref={root} onPointerEnter={() => setHover(true)} onPointerLeave={() => setHover(false)}>
      <div role="tablist" aria-label="From question to checked answer" onKeyDown={onKeyDown} className="relative grid grid-cols-5">
        <span className="dots-h absolute top-[0.9375rem] right-[10%] left-[10%] [--dot:color-mix(in_oklab,var(--muted)_55%,transparent)]" aria-hidden />
        <span className="dots-h dots-fast absolute top-[0.9375rem] left-[10%] transition-[width] duration-700 ease-[cubic-bezier(0.22,1,0.36,1)] [--dot:var(--accent)] motion-reduce:transition-none" style={{ width: `${(active / last) * 80}%` }} aria-hidden />
        {STAGES.map((stage, i) => (
          <button key={stage.name} id={`stage-tab-${i}`} role="tab" type="button" aria-selected={i === active} aria-controls="stage-panel" aria-label={stage.name} tabIndex={i === active ? 0 : -1} onClick={() => choose(i)} onPointerEnter={(event) => event.pointerType === 'mouse' && setActive(i)} className="group relative flex min-h-11 cursor-pointer flex-col items-center gap-3 rounded-lg px-1 pt-2.5 text-center focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent">
            <span className={`relative z-10 size-3.5 rounded-full border-2 transition-all duration-300 ${i <= active ? 'border-accent bg-accent' : 'border-line bg-page group-hover:border-accent'} ${i === active ? 'scale-[1.35]' : ''}`} />
            <span className={`hidden text-sm leading-snug transition-colors md:block ${i === active ? 'font-semibold text-ink' : 'text-muted group-hover:text-ink'}`}>{stage.name}</span>
          </button>
        ))}
      </div>

      <div id="stage-panel" role="tabpanel" aria-labelledby={`stage-tab-${active}`} className="glass-panel mt-10 rounded-3xl p-6 sm:p-8 lg:min-h-[27rem]">
        <div key={active} className="pop-in grid gap-8 lg:grid-cols-12 lg:gap-x-10">
          <div className="lg:col-span-4">
            <h3 className="font-display text-[clamp(1.5rem,1.2rem+1vw,2.125rem)] leading-tight">{STAGES[active].name}</h3>
            <p className="mt-3 leading-relaxed text-ink">{STAGES[active].summary}</p>
          </div>
          <div className="lg:col-span-8">{STAGES[active].body}</div>
        </div>
      </div>
    </div>
  )
}
