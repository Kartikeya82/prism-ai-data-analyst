import { useState, type CSSProperties } from 'react'
import { REGIONS, TOTAL, millions } from '../example'

const step = (i: number) => ({ '--i': i }) as CSSProperties
const top = Math.max(...REGIONS.map((region) => region.revenue))

const STEPS = [
  { name: 'Build it in Studio', text: 'Describe a dashboard in plain English. Every tile is a read-only query, checked against the data.', panel: 0 },
  { name: 'Export', text: 'Export gives one zip: a Power BI project with its model and report, and your data as Parquet.', panel: 1 },
  { name: 'Point it at the data', text: 'Unzip it, open the .pbip file in Power BI Desktop, and set the DataFolder parameter to the zip’s data folder.', panel: 1 },
  { name: 'Carry on in Power BI', text: 'The same tiles, as DAX measures and visuals. Keep editing, add data, or publish it yourself.', panel: 2 },
] as const

const FILES = ['retail_sales.pbip', 'retail_sales.SemanticModel/  TMDL model', 'retail_sales.Report/  PBIR pages', 'data/data.parquet  every row', 'README.txt  steps and known differences']

function Bars() {
  return (
    <ul className="mt-4 grid gap-2.5">
      {REGIONS.map((region) => (
        <li key={region.name} className="grid grid-cols-[3.5rem_1fr_3.25rem] items-center gap-2 text-xs">
          <span className="text-muted">{region.name}</span>
          <span className="h-3 rounded-sm" style={{ width: `${(region.revenue / top) * 100}%`, background: region.color }} aria-hidden />
          <span className="text-right tabular-nums">{millions(region.revenue)}</span>
        </li>
      ))}
    </ul>
  )
}

function Tile({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-line bg-card p-4">
      <p className="text-xs text-muted">{title}</p>
      {children}
    </div>
  )
}

// Studio's dashboard, the zip it exports, and the same report in Power BI. Pointing at a step lights its panel.
export function PowerBiExport() {
  const [active, setActive] = useState(0)
  const lit = STEPS[active].panel
  const panel = (n: number) => `rounded-2xl border p-5 transition-[opacity,border-color] duration-300 ${n === lit ? 'border-accent opacity-100' : 'border-line opacity-60'}`

  return (
    <div className="mt-14">
      <div className="grid items-stretch gap-6 lg:grid-cols-[1fr_auto_0.8fr_auto_1fr]" data-anim style={step(2)}>
        <figure className={panel(0)}>
          <figcaption className="font-display text-xl">Prism Studio</figcaption>
          <div className="mt-4 grid gap-3">
            <Tile title="Total revenue">
              <p className="mt-1 font-display text-3xl tabular-nums">{millions(TOTAL)}</p>
              <p className="mt-1 text-xs text-accent">Verified</p>
            </Tile>
            <Tile title="Revenue by region">
              <Bars />
            </Tile>
          </div>
        </figure>

        <span className="hidden self-center text-2xl text-muted lg:block" aria-hidden>
          ›
        </span>

        <figure className={panel(1)}>
          <figcaption className="font-display text-xl">retail_sales.zip</figcaption>
          <ul className="mt-4 grid gap-2 font-mono text-xs">
            {FILES.map((file) => (
              <li key={file} className="rounded-lg border border-line bg-card px-3 py-2 break-words">
                {file}
              </li>
            ))}
          </ul>
          <p className="mt-4 rounded-lg bg-accent/10 px-3 py-2 text-xs">
            DataFolder = <span className="font-mono">C:\…\retail_sales\data\</span>
          </p>
        </figure>

        <span className="hidden self-center text-2xl text-muted lg:block" aria-hidden>
          ›
        </span>

        <figure className={panel(2)}>
          <figcaption className="font-display text-xl">Power BI Desktop</figcaption>
          <div className="mt-4 grid gap-3">
            <Tile title="Total revenue  (DAX: SUM)">
              <p className="mt-1 font-display text-3xl tabular-nums">{millions(TOTAL)}</p>
              <p className="mt-1 text-xs text-muted">Same number as Studio</p>
            </Tile>
            <Tile title="Revenue by region">
              <Bars />
            </Tile>
          </div>
        </figure>
      </div>

      <ol className="mt-12 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
        {STEPS.map((item, n) => (
          <li key={item.name} data-anim style={step(n + 3)} onPointerEnter={(event) => event.pointerType === 'mouse' && setActive(n)}>
            <button type="button" aria-pressed={n === active} onClick={() => setActive(n)} onFocus={() => setActive(n)} className={`cursor-pointer border-b-2 pb-1 text-left font-display text-xl transition-colors focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent ${n === active ? 'border-accent' : 'border-transparent text-muted hover:text-ink'}`}>
              {n + 1}. {item.name}
            </button>
            <p className="mt-3 leading-relaxed text-muted">{item.text}</p>
          </li>
        ))}
      </ol>

      <p className="mt-10 border-t border-line pt-4 text-sm text-muted" data-anim style={step(8)}>
        Checked in Power BI Desktop: 18 test dashboards opened and every value compared with Studio’s, with no mismatches.
        Box plots, bullet and sankey charts stay in Studio, the data can be up to 200 MB, and the README in the zip lists the known
        differences.
      </p>
    </div>
  )
}
