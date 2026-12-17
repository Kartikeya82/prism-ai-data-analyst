import ChoicePicker from './ChoicePicker'
import DateRangePicker from './DateRangePicker'
import type { Action } from './interactions'
import { fieldLabel } from './fieldNames'
import type { Choices, DateRange, Spec, SpecFilter, StudioState } from './types'

// One control per filter: a drop-down list to tick for a category, a calendar that drops down for a date range.
export default function FilterBar({ spec, state, choices, onAction, filters = spec.filters }: { spec: Spec; state: StudioState; choices: Record<string, Choices>; onAction: (a: Action) => void; filters?: SpecFilter[] }) {
  if (!filters.length) return null
  return (
    <div className="flex flex-wrap items-start gap-3" role="group" aria-label="Filters">
      {filters.map((f) => {
        const here = choices[f.id]
        if (f.kind === 'date') {
          const range = (state.filters[f.id] as DateRange | undefined) ?? {}
          const set = (next: DateRange) => onAction({ type: 'set_filter', filter: f.id, value: next })
          return (
            <DateRangePicker key={f.id} field={fieldLabel(spec, f.field)} value={range} min={here?.min} max={here?.max} onApply={set} />
          )
        }
        const picked = (state.filters[f.id] as string[] | undefined) ?? []
        return <ChoicePicker key={f.id} field={fieldLabel(spec, f.field)} picked={picked} choices={here} onApply={(next) => onAction({ type: 'set_filter', filter: f.id, value: next })} />
      })}
    </div>
  )
}
