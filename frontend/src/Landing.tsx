import type { CSSProperties } from 'react'
import { Logo } from './components/Logo'
import { Panels } from './components/Panels'
import { Pipeline } from './components/Pipeline'
import { PrismSplit } from './components/PrismSplit'
import { RoadmapTrack } from './components/Roadmap'
import { Reveal } from './components/Reveal'
import { ThemeSwitch } from './components/ThemeSwitch'
import { markOpening } from './opening'
import { useTheme } from './theme'

const wrap = 'mx-auto w-full max-w-[76rem] px-5 md:px-10'
const section = 'border-t border-line py-[clamp(6rem,12vw,11rem)]'
const tight = 'border-t border-line py-[clamp(4rem,8vw,7rem)]'
const h2 = 'font-display text-[clamp(2rem,1.3rem+2.8vw,3.75rem)] leading-[1.04] tracking-[-0.015em]'
const lead = 'mt-6 max-w-[54ch] text-[clamp(1.0625rem,1rem+0.35vw,1.25rem)] leading-relaxed text-muted'
const primary =
  'cta inline-flex min-h-12 items-center justify-center rounded-lg bg-accent px-7 font-semibold text-on-accent'

const step = (i: number) => ({ '--i': i }) as CSSProperties

const LIVE = [
  {
    name: 'A watched folder',
    steps: ['You name a folder on this computer.', 'A CSV, Parquet or JSON file lands in it.', 'Prism waits until the file stops growing, loads it, and shows which columns were added, removed or changed.', 'You ask about it like any other file.'],
    limit: 'Local folders only. Subfolders are not watched.',
  },
  {
    name: 'A polled API',
    steps: ['You give the address of a JSON API and how often to read it.', 'Prism makes a plain GET at that interval.', 'The reply becomes a table and a dataset.', 'If the columns change, you get an alert and a new version.'],
    limit: 'One address you name. No login is sent and redirects are not followed. https, or http on localhost.',
  },
  {
    name: 'A Kafka stream',
    steps: ['Events go into a Kafka topic.', 'Spark reads them in 10-second batches and appends them to a Delta table.', 'The Live stream panel shows rows, latency and schema drift.', 'Each batch is logged to MLflow, and one click turns the table into a dataset to ask about.'],
    limit: 'Runs on this computer in Docker. The events come from a simulated producer.',
  },
] as const

const PHASES = [
  { name: 'Foundation', weeks: 5, when: 'Weeks 1 to 5', goal: '“show me total revenue by region”', status: 'Built: load a file, ask about it, and get the finding, table, method, query and a basic check.' },
  { name: 'Exploratory analysis', weeks: 4, when: 'Weeks 6 to 9', goal: '“perform EDA on this dataset”', status: 'Built: ask for an exploration and get a full, checked report with charts, which you can download as one file.' },
  { name: 'Cleaning, statistics and models', weeks: 7, when: 'Weeks 10 to 16', goal: '“predict whether an order will be returned”', status: 'Built: clean the data with your approval, test hypotheses, fit regressions, compare models and see which columns mattered.' },
  { name: 'Tracking, live data and streaming', weeks: 7, when: 'Weeks 17 to 23', goal: 'MLflow runs, watched folders, live APIs and Kafka', status: 'Built: every answer is an MLflow run you can compare, new files and API data arrive by themselves, and a Kafka stream is summarised live.' },
  { name: 'Polish and final video', weeks: 4, when: 'Weeks 24 to 27', goal: 'Reports, demos, the write-up and a film', status: 'Not started' },
]

// Raise this as weeks pass their check; the roadmap lights up to match.
const WEEKS_BUILT = 23

export default function Landing() {
  const { dark, toggle } = useTheme()

  return (
    <div className="overflow-x-clip">
      <title>Prism: an AI data analyst you can check</title>
      <header className={`${wrap} flex items-center gap-3 py-6`}>
        <Logo />
        <div className="ml-auto">
          <ThemeSwitch dark={dark} onToggle={toggle} />
        </div>
        <a href="/app" onClick={markOpening} className="cta hidden min-h-10 items-center rounded-lg border border-line bg-card px-4 text-sm font-semibold sm:inline-flex">
          Open the workspace
        </a>
      </header>

      <main>
        <section className="pt-[clamp(2.5rem,5vw,4.5rem)] pb-[clamp(6rem,10vw,9rem)]">
          <div className={wrap}>
            <h1 className="font-display text-[clamp(2.4rem,1rem+6vw,6rem)] leading-[0.98] font-[380] tracking-[-0.022em]">
              <span className="intro block">Ask your data.</span>
              <span className="intro block text-accent" style={step(1)}>
                Check every answer.
              </span>
            </h1>
            <div className="intro mt-8 grid gap-8 lg:grid-cols-12 lg:items-end lg:gap-x-10" style={step(2)}>
              <p className="max-w-[54ch] text-[clamp(1.0625rem,1rem+0.35vw,1.25rem)] leading-relaxed text-muted lg:col-span-6">
                Prism is an AI data analyst for files on your own machine. The aim: ask a question in
                plain English, and get the finding, the method, the query and the check behind it.
              </p>
              <div className="lg:col-span-5 lg:col-start-8">
                <div className="flex flex-wrap items-center gap-6">
                  <a href="/app" onClick={markOpening} className={primary}>
                    Open the workspace
                  </a>
                  <a href="#roadmap" className="underline-draw font-semibold">
                    See what is built
                  </a>
                </div>
                <p className="mt-4 text-sm text-muted">
                  Early build. Load a file and ask about it; deeper analysis comes next.
                </p>
              </div>
            </div>
            <div className="mt-14 lg:mt-8">
              <PrismSplit />
            </div>
          </div>
        </section>

        <Reveal className={section}>
          <div className={wrap} data-anim>
            <h2 className={`${h2} max-w-[20ch]`}>A preview of the workspace, running on this page.</h2>
            <p className={lead}>
              Switch between the chart, the table and the SQL. This is an example computed from the
              demo file. In the workspace, ask for a distribution or a correlation to get interactive charts.
            </p>
          </div>
          <figure className="mx-auto mt-14 w-full max-w-[96rem] px-3" data-anim style={step(2)}>
            <div className="showcase flex flex-col rounded-2xl">
              <Panels />
            </div>
            <figcaption className="mt-5 text-center text-sm text-muted">
              Example data: retail_sales.csv, a synthetic file of 50,000 orders.
            </figcaption>
          </figure>
        </Reveal>

        <Reveal className={tight}>
          <div className={wrap}>
            <h2 className={`${h2} max-w-[20ch]`} data-anim>Every answer can be checked.</h2>
            <p className={lead} data-anim style={step(1)}>
              Follow one question through Prism. Pick a stage to see what happens there.
            </p>
            <div className="mt-12" data-anim style={step(2)}>
              <Pipeline />
            </div>
          </div>
        </Reveal>

        <Reveal id="live-data" className={tight}>
          <div className={wrap}>
            <h2 className={`${h2} max-w-[20ch]`} data-anim>Data that arrives by itself.</h2>
            <p className={lead} data-anim style={step(1)}>
              Besides uploads, Prism can pick up new data on its own. Whatever arrives becomes an ordinary dataset, so the same checked answers work on every source.
            </p>
            <div className="mt-14 grid gap-14 lg:grid-cols-3 lg:gap-x-10">
              {LIVE.map((source, column) => (
                <div key={source.name} data-anim style={step(column * 2 + 2)}>
                  <h3 className="font-display text-2xl">{source.name}</h3>
                  <div className="relative mt-6">
                  <span className="dots-v absolute inset-y-0 -left-0.5 [--dot:color-mix(in_oklab,var(--muted)_55%,transparent)]" aria-hidden />
                  <ol className="grid gap-5">
                    {source.steps.map((text, n) => (
                      <li key={text} className="flow-step relative pl-6 leading-relaxed text-muted" style={{ '--n': n, '--c': column } as CSSProperties}>
                        <span className="flow-dot absolute top-[0.6em] -left-[0.3125rem] size-2.5 rounded-full bg-accent" aria-hidden />
                        {text}
                      </li>
                    ))}
                  </ol>
                  </div>
                  <p className="mt-6 border-t border-line pt-4 text-sm text-muted">{source.limit}</p>
                </div>
              ))}
            </div>
          </div>
        </Reveal>

        <Reveal id="roadmap" className={section}>
          <div className={wrap}>
            <h2 className={`${h2} max-w-[20ch]`} data-anim>Built in five phases, one checkpoint at a time.</h2>
            <RoadmapTrack phases={PHASES} built={WEEKS_BUILT} />
          </div>
        </Reveal>

        <Reveal className={`${section} text-center`}>
          <div className={wrap} data-anim>
            <h2 className="font-display text-[clamp(2.75rem,1.5rem+5vw,6rem)] leading-none tracking-[-0.02em]">Have a look around.</h2>
            <p className={`${lead} mx-auto`}>
              The workspace starts empty. Load a file to see its columns and first rows.
            </p>
            <a href="/app" onClick={markOpening} className={`${primary} mt-10`}>
              Open the workspace
            </a>
          </div>
        </Reveal>
      </main>

      <footer className={`${wrap} border-t border-line py-10 text-sm text-muted`}>
        Prism. Phase 4 of 5 built. Example figures come from a synthetic demo file.
      </footer>
    </div>
  )
}
