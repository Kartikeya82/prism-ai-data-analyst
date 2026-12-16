import type { Action } from './interactions'
import type { Spec, StudioState } from './types'

const GRAINS = ['year', 'quarter', 'month'] as const

// Shown only when a tile groups by date. The state's grain overrides every date dimension's own.
export default function GrainSwitch({ spec, state, onAction }: { spec: Spec; state: StudioState; onAction: (a: Action) => void }) {
  const dated = spec.dimensions.filter((d) => d.grain)
  if (!dated.length) return null
  const now = state.grain ?? dated[0].grain
  return (
    <div role="group" aria-label="Group dates by" className="card inline-flex overflow-hidden text-sm">
      {GRAINS.map((g) => (
        <button key={g} type="button" aria-pressed={now === g} className="px-3 py-2" style={{ background: now === g ? 'var(--accent)' : 'transparent', color: now === g ? 'var(--on-accent)' : 'inherit' }} onClick={() => onAction({ type: 'set_grain', grain: g })}>
          {g[0].toUpperCase() + g.slice(1)}
        </button>
      ))}
    </div>
  )
}
