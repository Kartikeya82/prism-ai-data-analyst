import { useState } from 'react'
import { ErrorCard } from './ErrorCard'

export type CleaningStep = { id: string; kind: string; column: string | null; citation: string; default_on: boolean }
export type Cleaning = { steps: CleaningStep[]; flagged: string[] }

const names: Record<string, string> = {
  drop_duplicates: 'Remove duplicate rows',
  drop_column: 'Drop column',
  cast_numeric: 'Convert to numbers',
  cast_datetime: 'Convert to dates',
  impute_median: 'Fill gaps with the median',
  impute_mode: 'Fill gaps with the most frequent value',
  one_hot: 'One-hot encode',
  label: 'Label encode',
  standard: 'Standardise',
  minmax: 'Rescale to 0–1',
  datetime_parts: 'Add date parts',
  log: 'Add the log',
  squared: 'Add the square',
  interaction: 'Add the product',
}

// The steps Prism proposes, each with its reason and a switch. Nothing changes until "Apply".
export function CleaningApproval({ cleaning, onApply }: { cleaning: Cleaning; onApply: (approved: string[]) => Promise<void> }) {
  const [on, setOn] = useState(() => new Set(cleaning.steps.filter((step) => step.default_on).map((step) => step.id)))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const toggle = (id: string) =>
    setOn((before) => {
      const next = new Set(before)
      if (!next.delete(id)) next.add(id)
      return next
    })

  const apply = async () => {
    setBusy(true)
    setError(null)
    try {
      await onApply(cleaning.steps.filter((step) => on.has(step.id)).map((step) => step.id))
    } catch (failure) {
      setError((failure as Error).message)
      setBusy(false)
    }
  }

  return (
    <section aria-labelledby="cleaning-heading" className="card mt-4 p-5">
      <h3 id="cleaning-heading" className="font-semibold">
        Choose what to apply
      </h3>
      <p className="mt-1 text-sm text-muted">Your file is not changed. The result is saved as a new version, and your questions use it from then on.</p>
      <ul className="mt-3 grid gap-2">
        {cleaning.steps.map((step) => (
          <li key={step.id}>
            <label className={`flex min-h-11 cursor-pointer items-start gap-3 rounded-lg border p-3 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent ${on.has(step.id) ? 'border-accent bg-card' : 'border-line bg-soft'}`}>
              <input type="checkbox" checked={on.has(step.id)} onChange={() => toggle(step.id)} disabled={busy} className="mt-1 size-4 shrink-0 accent-[var(--color-accent)]" />
              <span className="min-w-0 text-sm">
                <span className="block font-semibold">
                  {names[step.kind]}
                  {step.column && <span className="font-normal text-muted"> · {step.column}</span>}
                  {!step.default_on && <span className="ml-2 rounded-md border border-line px-1.5 py-0.5 text-xs font-normal text-muted">off until you choose it</span>}
                </span>
                <span className="mt-0.5 block leading-relaxed break-words text-muted">{step.citation}</span>
              </span>
            </label>
          </li>
        ))}
      </ul>
      {cleaning.flagged.length > 0 && (
        <div className="mt-3 text-sm text-muted">
          <p className="font-semibold text-ink">Reported, not changed</p>
          <ul className="mt-1 list-disc pl-5">
            {cleaning.flagged.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </div>
      )}
      <button type="button" onClick={apply} disabled={busy || on.size === 0} className="mt-4 min-h-11 cursor-pointer rounded-lg bg-accent px-4 font-bold text-on-accent disabled:cursor-not-allowed disabled:opacity-60">
        {busy ? 'Applying…' : on.size === 0 ? 'Choose at least one step' : `Apply ${on.size} step${on.size === 1 ? '' : 's'}`}
      </button>
      {error && <ErrorCard title="Couldn’t apply the steps" message={error} />}
    </section>
  )
}
