import type { Scene } from '../example'

// Bars grow to their height when `grown` turns true; the label of each bar appears after it.
export function RegionChart({ scene, grown = true }: { scene: Scene; grown?: boolean }) {
  const max = scene.ticks[0]
  return (
    <figure aria-label={`Bar chart: ${scene.title.toLowerCase()}`}>
      <div className="grid grid-cols-[2.5rem_minmax(0,1fr)] gap-2">
        <div className="-my-1.5 flex h-[calc(14rem+0.75rem)] flex-col justify-between text-right text-xs text-muted tabular-nums" aria-hidden>
          {scene.ticks.map((tick) => (
            <span key={tick} className="leading-none">
              {scene.tickLabel(tick)}
            </span>
          ))}
        </div>
        <div className="relative h-56">
          <div className="absolute inset-0 flex flex-col justify-between" aria-hidden>
            {scene.ticks.map((tick) => (
              <span key={tick} className="border-t border-dashed border-line" />
            ))}
          </div>
          <div className="relative flex h-full items-end justify-around">
            {scene.bars.map((bar, i) => (
              <div
                key={bar.name}
                className="relative w-[min(4.5rem,18%)] rounded-t-md transition-[height,filter] duration-[900ms] ease-out hover:brightness-110"
                style={{ height: grown ? `${(bar.value / max) * 100}%` : '0%', background: bar.color, transitionDelay: grown ? `${i * 130}ms` : '0ms' }}
              >
                <span
                  className="absolute -top-8 left-1/2 -translate-x-1/2 rounded-md bg-ink px-2 py-0.5 text-xs font-semibold text-card tabular-nums transition-opacity duration-500"
                  style={{ opacity: grown ? 1 : 0, transitionDelay: grown ? `${700 + i * 130}ms` : '0ms' }}
                >
                  {scene.valueLabel(bar.value)}
                </span>
              </div>
            ))}
          </div>
        </div>
        <span />
        <div className="flex justify-around text-sm font-medium">
          {scene.bars.map((bar) => (
            <span key={bar.name} className="w-[min(4.5rem,18%)] text-center">
              {bar.name}
            </span>
          ))}
        </div>
      </div>
    </figure>
  )
}
