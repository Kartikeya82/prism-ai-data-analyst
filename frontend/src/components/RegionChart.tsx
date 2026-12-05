import { REGIONS, millions } from '../example'

const MAX = 25e6
const TICKS = [25e6, 20e6, 15e6, 10e6, 5e6, 0]

export function RegionChart() {
  return (
    <figure aria-label="Bar chart of total revenue by region">
      <div className="grid grid-cols-[2.5rem_minmax(0,1fr)] gap-2">
        <div className="-my-1.5 flex h-[calc(14rem+0.75rem)] flex-col justify-between text-right text-xs text-muted tabular-nums" aria-hidden>
          {TICKS.map((tick) => (
            <span key={tick} className="leading-none">
              {tick / 1e6}M
            </span>
          ))}
        </div>
        <div className="relative h-56">
          <div className="absolute inset-0 flex flex-col justify-between" aria-hidden>
            {TICKS.map((tick) => (
              <span key={tick} className="border-t border-dashed border-line" />
            ))}
          </div>
          <div className="relative flex h-full items-end justify-around">
            {REGIONS.map((region) => (
              <div
                key={region.name}
                className="group relative w-[min(4.5rem,18%)] rounded-t-2xl transition-[filter] duration-150 hover:brightness-110"
                style={{
                  height: `${(region.revenue / MAX) * 100}%`,
                  background: `linear-gradient(to bottom, ${region.color}, color-mix(in srgb, ${region.color} 35%, var(--card)))`,
                }}
              >
                <span className="absolute -top-8 left-1/2 -translate-x-1/2 rounded-full bg-ink px-2.5 py-0.5 text-xs font-semibold text-card tabular-nums">
                  {millions(region.revenue)}
                </span>
              </div>
            ))}
          </div>
        </div>
        <span />
        <div className="flex justify-around text-sm font-medium">
          {REGIONS.map((region) => (
            <span key={region.name} className="w-[min(4.5rem,18%)] text-center">
              {region.name}
            </span>
          ))}
        </div>
      </div>
    </figure>
  )
}
