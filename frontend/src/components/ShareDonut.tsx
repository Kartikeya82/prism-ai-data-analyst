import type { Scene } from '../example'

// `sweep` (0 to 1) is how much of the ring is drawn, so that it can be animated by the caller.
export function ShareDonut({ scene, sweep = 1 }: { scene: Scene; sweep?: number }) {
  const total = scene.bars.reduce((sum, bar) => sum + bar.value, 0)
  const stops = scene.bars.map((bar, i) => {
    const from = scene.bars.slice(0, i).reduce((sum, b) => sum + b.value, 0)
    return `${bar.color} ${(from / total) * 100 * sweep}% ${((from + bar.value) / total) * 100 * sweep}%`
  })
  stops.push(`transparent ${sweep * 100}% 100%`)
  return (
    <section data-extra className="card p-5" aria-labelledby="share-heading">
      <h3 id="share-heading" className="font-semibold">
        Share of {scene.title.split(' ')[0].toLowerCase()}
      </h3>
      <div className="mx-auto mt-5 grid size-36 place-items-center rounded-full bg-soft" style={{ background: `conic-gradient(${stops.join(', ')}), var(--soft)` }} aria-hidden>
        <div className="grid size-24 place-items-center rounded-full bg-card text-xl font-bold tabular-nums">{scene.centre}</div>
      </div>
      <ul className="mt-5 space-y-2 text-sm tabular-nums">
        {scene.bars.map((bar) => (
          <li key={bar.name} className="flex items-center gap-2">
            <span className="size-2.5 rounded-sm" style={{ background: bar.color }} />
            {bar.name}
            <span className="ml-auto text-muted">{((bar.value / total) * 100).toFixed(1)}%</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
