import { useState, type CSSProperties } from 'react'

const step = (i: number) => ({ '--i': i }) as CSSProperties

const SOURCES = [
  {
    name: 'A watched folder',
    steps: ['You name a folder on this computer.', 'A CSV, Parquet or JSON file lands in it.', 'Prism waits until the file stops growing, loads it, and shows which columns were added, removed or changed.', 'You ask about it like any other file.'],
    limit: 'Local folders only. Subfolders are not watched.',
    summary: 'Whatever lands in the folder is read the same way as an upload.',
    hood: ['A file system watcher notices the new file. A half-copied file is not read: Prism waits until its size has stopped changing.', 'The file is typed by Prism’s own rules, exactly as an uploaded file is, and becomes an ordinary dataset.', 'Its columns are compared with the previous file from the same folder, and the differences are listed.', 'The watch is picked up again when Prism restarts.'],
  },
  {
    name: 'A polled API',
    steps: ['You give the address of a JSON API and how often to read it.', 'Prism makes a plain GET at that interval.', 'The reply becomes a table and a dataset.', 'If the columns change, you get an alert and a new version.'],
    limit: 'One address you name. No login is sent and redirects are not followed. https, or http on localhost.',
    summary: 'The only place where Prism reaches out over the network, and only to the one address you name.',
    hood: ['A GET request with a 10 second timeout and a 50 MB cap. No login, no cookies, no redirects.', 'The interval runs from 10 seconds to 24 hours.', 'Nested JSON is flattened into columns. The same columns update one dataset in place; new columns start a new version.', 'A failing address shows its error once, not on every poll.'],
  },
  {
    name: 'A Kafka stream',
    steps: ['Events go into a Kafka topic.', 'Spark reads them in 10-second batches and appends them to a Delta table.', 'The Live stream panel shows rows, latency and schema drift.', 'Each batch is logged to MLflow, and one click turns the table into a dataset to ask about.'],
    limit: 'Runs on this computer in Docker. The events come from a simulated producer.',
    summary: 'The same shape as a production stream, run on one machine.',
    hood: ['A producer script sends sensor or transaction events to a single Kafka broker in Docker.', 'Spark Structured Streaming reads the topic in 10-second micro-batches and appends them to a Delta table on disk.', 'The panel reads that table and refreshes every 5 seconds. A field that was not there before is flagged as schema drift.', 'Every batch is recorded as a run in MLflow’s prism-stream experiment.'],
  },
] as const

// The three ways data arrives. Pointing at one (or tapping its name) lights its steps and opens how it works
// underneath; the other two keep their dotted lines moving, dimmed.
export function LiveSources() {
  const [active, setActive] = useState(0)
  const source = SOURCES[active]

  return (
    <div className="mt-14">
      <div className="grid gap-14 lg:grid-cols-3 lg:gap-x-10">
        {SOURCES.map((item, column) => (
          <div key={item.name} data-anim data-on={column === active || undefined} style={step(column * 2 + 2)} onPointerEnter={(event) => event.pointerType === 'mouse' && setActive(column)}>
            <h3>
              <button type="button" aria-pressed={column === active} onClick={() => setActive(column)} onFocus={() => setActive(column)} className={`cursor-pointer border-b-2 pb-1 text-left font-display text-2xl transition-colors focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent ${column === active ? 'border-accent' : 'border-transparent text-muted hover:text-ink'}`}>
                {item.name}
              </button>
            </h3>
            <div className="relative mt-6">
              <span className="dots-v absolute inset-y-0 -left-0.5 [--dot:color-mix(in_oklab,var(--muted)_55%,transparent)]" aria-hidden />
              <ol className="grid gap-5">
                {item.steps.map((text, n) => (
                  <li key={text} className="flow-step relative pl-6 leading-relaxed text-muted" style={{ '--n': n } as CSSProperties}>
                    <span className={`flow-dot absolute top-[0.6em] -left-[0.3125rem] size-2.5 rounded-full ${column === active ? 'bg-accent' : 'bg-muted/55'}`} aria-hidden />
                    {text}
                  </li>
                ))}
              </ol>
            </div>
            <p className="mt-6 border-t border-line pt-4 text-sm text-muted">{item.limit}</p>
          </div>
        ))}
      </div>

      <div aria-live="polite" className="glass-panel mt-12 rounded-3xl p-6 sm:p-8 lg:min-h-[17rem]" data-anim style={step(8)}>
        <div key={active} className="pop-in grid gap-6 lg:grid-cols-12 lg:gap-x-10">
          <div className="lg:col-span-4">
            <h3 className="font-display text-[clamp(1.5rem,1.2rem+1vw,2.125rem)] leading-tight">How it works underneath</h3>
            <p className="mt-3 leading-relaxed text-ink">
              <span className="font-semibold">{source.name}.</span> {source.summary}
            </p>
          </div>
          <ul className="lg:col-span-8">
            {source.hood.map((text) => (
              <li key={text} className="border-t border-line py-3 leading-relaxed text-muted">
                {text}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  )
}
