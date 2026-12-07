import { useCallback, useEffect, useRef, useState } from 'react'
import { request } from '../api'
import { ErrorCard } from './ErrorCard'

type Run = { id: string; started: number; params: Record<string, string>; metrics: Record<string, number>; tags: Record<string, string>; badges: string[] }
type Compared = { runs: Run[]; metrics: string[]; differing: string[] }

const MAX = 3
const when = (ms: number) => new Date(ms).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' })
const number = (value: number | undefined) => (value === undefined ? '–' : Number.isInteger(value) ? String(value) : value.toPrecision(4))

// Every answer is recorded as an MLflow run; this lists them and sets two or three side by side.
export function RunsMenu({ onOpen }: { onOpen: (answerId: string) => void }) {
  const [open, setOpen] = useState(false)
  const [runs, setRuns] = useState<Run[] | null>(null)
  const [notSaved, setNotSaved] = useState(0)
  const [picked, setPicked] = useState<string[]>([])
  const [compared, setCompared] = useState<Compared | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [kept, setKept] = useState<{ run: string; finding: string; method_citation: string; validation_note: string } | null>(null)
  const root = useRef<HTMLDivElement>(null)

  const load = useCallback(
    () =>
      request('/runs').then(
        (body: { runs: Run[]; not_saved: number }) => {
          setRuns(body.runs)
          setNotSaved(body.not_saved)
        },
        (failure: Error) => setError(failure.message),
      ),
    [],
  )
  useEffect(() => {
    load()
  }, [load, open])

  useEffect(() => {
    if (!open) return
    const outside = (event: PointerEvent) => !root.current?.contains(event.target as Node) && setOpen(false)
    const escape = (event: KeyboardEvent) => event.key === 'Escape' && setOpen(false)
    addEventListener('pointerdown', outside)
    addEventListener('keydown', escape)
    return () => {
      removeEventListener('pointerdown', outside)
      removeEventListener('keydown', escape)
    }
  }, [open])

  const toggle = (id: string) => {
    setCompared(null)
    setPicked(picked.includes(id) ? picked.filter((p) => p !== id) : [...picked, id].slice(-MAX))
  }
  // Reopens the run's answer in its chat. If the chat is gone, shows what the run itself kept.
  const reopen = async (run: Run) => {
    setError(null)
    setKept(null)
    try {
      if (run.tags.answer_id) {
        await request(`/chats/answer/${run.tags.answer_id}`)
        onOpen(run.tags.answer_id)
        return setOpen(false)
      }
    } catch (failure) {
      if ((failure as { status?: number }).status !== 404) return setError((failure as Error).message)
    }
    try {
      setKept({ run: run.id, ...(await request(`/runs/${run.id}/answer`)) })
    } catch (failure) {
      setError((failure as Error).message)
    }
  }
  const compare = async () => {
    setError(null)
    try {
      setCompared(await request(`/runs/compare?ids=${picked.join(',')}`))
    } catch (failure) {
      setError((failure as Error).message)
    }
  }

  return (
    <div ref={root} className="relative">
      <button
        type="button"
        aria-expanded={open}
        aria-haspopup="dialog"
        onClick={() => setOpen(!open)}
        title="Recorded runs"
        className="flex min-h-11 cursor-pointer items-center gap-2 rounded-full border border-line bg-card px-4 text-sm font-semibold hover:border-accent"
      >
        <svg viewBox="0 0 24 24" className="size-4 text-accent" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M4 20V10M10 20V4M16 20v-8M22 20H2" />
        </svg>
        <span className="hidden sm:inline">Runs</span>
        {notSaved > 0 && <span className="rounded-full bg-accent px-2 py-0.5 text-xs font-bold text-on-accent">{notSaved} not saved</span>}
      </button>

      {open && (
        <div role="dialog" aria-label="Recorded runs" className="absolute right-0 z-30 mt-2 max-h-[80dvh] w-[min(46rem,calc(100vw-1.5rem))] overflow-y-auto rounded-2xl border border-line bg-card p-5 text-left text-sm shadow-xl">
          <h2 className="text-lg font-semibold">Recorded runs</h2>
          <p className="mt-1 text-muted">Every answer is saved as a run with its method, check and plots, on this computer only. Open one to see its answer again, or pick two or three to compare.</p>
          {notSaved > 0 && (
            <p role="alert" className="mt-3 rounded-lg border border-accent p-3">
              {notSaved} {notSaved === 1 ? 'run was' : 'runs were'} not saved since the backend started. The answers themselves were not affected; the backend log says why.
            </p>
          )}
          {error && <ErrorCard title="That did not work" message={error} />}

          {runs && runs.length === 0 && <p className="mt-4 text-muted">No runs yet. Ask a question and it appears here.</p>}
          {runs && runs.length > 0 && (
            <ul className="mt-4 grid gap-2">
              {runs.map((run) => (
                <li key={run.id}>
                  <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-line bg-soft p-3 has-[:checked]:border-accent">
                    <input type="checkbox" checked={picked.includes(run.id)} onChange={() => toggle(run.id)} className="mt-1 size-4" />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-semibold">{run.params.query}</span>
                      <span className="block text-xs text-muted">{when(run.started)}</span>
                      <span className="mt-1 flex flex-wrap gap-1.5">
                        {run.badges.map((badge) => (
                          <span key={badge} className="rounded-full border border-line px-2 py-0.5 text-xs">
                            {badge}
                          </span>
                        ))}
                      </span>
                    </span>
                  </label>
                  <button type="button" onClick={() => reopen(run)} className="mt-1 min-h-11 cursor-pointer px-3 text-sm font-semibold text-accent hover:underline">
                    Open this answer
                  </button>
                  {kept?.run === run.id && (
                    <div className="rounded-lg border border-line p-3">
                      <p className="font-semibold">{kept.finding}</p>
                      <p className="mt-2 text-muted">{kept.method_citation}</p>
                      <p className="mt-2 text-muted">{kept.validation_note}</p>
                      <p className="mt-2 text-xs text-muted">Its chat is not saved, so this is what the run itself kept.</p>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
          <button type="button" disabled={picked.length < 2} onClick={compare} className="mt-4 min-h-11 cursor-pointer rounded-lg bg-accent px-4 font-bold text-on-accent disabled:cursor-not-allowed disabled:opacity-50">
            {picked.length < 2 ? 'Pick two runs to compare' : `Compare ${picked.length} runs`}
          </button>

          {compared && (
            <div className="mt-5 overflow-x-auto">
              <table className="w-full min-w-[32rem] border-collapse text-left">
                <thead>
                  <tr>
                    <th className="border-b border-line p-2 font-semibold text-muted">&nbsp;</th>
                    {compared.runs.map((run) => (
                      <th key={run.id} className="border-b border-line p-2 align-top font-semibold">
                        {run.params.query}
                        <span className="mt-1 flex flex-wrap gap-1.5 font-normal">
                          {run.badges.map((badge) => (
                            <span key={badge} className="rounded-full border border-line px-2 py-0.5 text-xs">
                              {badge}
                            </span>
                          ))}
                        </span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(['tool', 'method', 'planned_by'] as const).map((tag) => (
                    <tr key={tag}>
                      <th scope="row" className="border-b border-line p-2 font-normal text-muted">
                        {tag.replace('_', ' ')}
                      </th>
                      {compared.runs.map((run) => (
                        <td key={run.id} className="border-b border-line p-2">
                          {run.tags[tag] || '–'}
                        </td>
                      ))}
                    </tr>
                  ))}
                  <tr>
                    <th scope="row" className="border-b border-line p-2 font-normal text-muted">
                      models used
                    </th>
                    {compared.runs.map((run) => (
                      <td key={run.id} className="border-b border-line p-2">
                        {run.params.llm_tier}
                      </td>
                    ))}
                  </tr>
                  {compared.metrics.map((name) => {
                    const differs = compared.differing.includes(name)
                    return (
                      <tr key={name} className={differs ? 'bg-soft font-semibold' : ''}>
                        <th scope="row" className="border-b border-line p-2 font-normal text-muted">
                          {name}
                          {differs && <span className="sr-only"> (differs)</span>}
                        </th>
                        {compared.runs.map((run) => (
                          <td key={run.id} className="border-b border-line p-2 font-mono tabular-nums">
                            {number(run.metrics[name])}
                          </td>
                        ))}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              <p className="mt-2 text-xs text-muted">Shaded rows differ between the runs. For the plots, open the MLflow page described in the README.</p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
