import { REGIONS, TOTAL, millions, share } from '../example'

// Conic-gradient stops: each region starts where the previous one ends.
const STOPS = REGIONS.map((region, index) => {
  const before = REGIONS.slice(0, index).reduce((sum, r) => sum + r.revenue, 0)
  return `${region.color} ${(before / TOTAL) * 100}% ${((before + region.revenue) / TOTAL) * 100}%`
}).join(', ')

export function ShareDonut() {
  return (
    <section data-extra className="card p-5" aria-labelledby="share-heading">
      <h3 id="share-heading" className="font-semibold">
        Share of revenue
      </h3>
      <div
        className="mx-auto mt-5 grid size-36 place-items-center rounded-full"
        style={{ background: `conic-gradient(${STOPS})` }}
        aria-hidden
      >
        <div className="grid size-24 place-items-center rounded-full bg-card text-xl font-bold tabular-nums">
          {millions(TOTAL)}
        </div>
      </div>
      <ul className="mt-5 space-y-2 text-sm tabular-nums">
        {REGIONS.map((region) => (
          <li key={region.name} className="flex items-center gap-2">
            <span className="size-2.5 rounded-sm" style={{ background: region.color }} />
            {region.name}
            <span className="ml-auto text-muted">{share(region.revenue)}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
