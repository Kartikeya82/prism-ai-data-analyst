import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { postJson, request } from '../api'
import { ErrorCard } from './ErrorCard'

type Tier = { tier: 'light' | 'reasoning'; label: string; model: string; provider: string; host: string; source: string; key_set: boolean; id: string | null }
type Added = { id: string; name: string; base_url: string; model: string; key_hint: string }
type State = { tiers: Tier[]; models: Added[] }

const field = 'min-h-11 w-full rounded-lg border border-line bg-soft px-3 text-sm'
const short = (model: string) => model.split('/').pop() ?? model

// A small button that says which models answer, and lets the user add their own.
export function ModelMenu() {
  const [open, setOpen] = useState(false)
  const [state, setState] = useState<State | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [form, setForm] = useState({ name: '', base_url: '', model: '', api_key: '' })
  const root = useRef<HTMLDivElement>(null)

  const load = useCallback(() => request('/models').then(setState, (failure: Error) => setError(failure.message)), [])
  useEffect(() => {
    load()
  }, [load])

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

  const act = async (label: string, call: () => Promise<State>) => {
    setBusy(label)
    setError(null)
    try {
      setState(await call())
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(null)
    }
  }
  const choose = (tier: string, id: string) => act(`Testing the model for ${tier}…`, () => postJson('/models/use', { tier, id: id || null }))
  const add = (event: FormEvent) => {
    event.preventDefault()
    act('Adding…', async () => {
      const next = await postJson('/models', form)
      setForm({ name: '', base_url: '', model: '', api_key: '' })
      return next
    })
  }
  const remove = (id: string) => act('Removing…', () => request(`/models/${id}`, { method: 'DELETE' }))

  const light = state?.tiers.find((t) => t.tier === 'light')
  return (
    <div ref={root} className="relative">
      <button
        type="button"
        aria-expanded={open}
        aria-haspopup="dialog"
        onClick={() => setOpen(!open)}
        title="Which model answers"
        className="flex min-h-11 cursor-pointer items-center gap-2 rounded-full border border-line bg-card px-4 text-sm font-semibold hover:border-accent"
      >
        <svg viewBox="0 0 24 24" className="size-4 text-accent" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M12 3v3M12 18v3M3 12h3M18 12h3M7 7l2 2M15 15l2 2M17 7l-2 2M9 15l-2 2" />
          <circle cx="12" cy="12" r="2.500" />
        </svg>
        <span className="hidden sm:inline">Model</span>
        <span className="max-w-32 truncate font-normal text-muted">{light ? short(light.model) : '…'}</span>
      </button>

      {open && (
        <div role="dialog" aria-label="Models" className="absolute right-0 z-30 mt-2 max-h-[80dvh] w-[min(26rem,calc(100vw-1.5rem))] overflow-y-auto rounded-2xl border border-line bg-card p-5 text-left text-sm shadow-xl">
          <h2 className="text-lg font-semibold">Models in use</h2>
          <p className="mt-1 text-muted">Prism&rsquo;s code decides every statistic and number. A model only picks a tool or words a sentence.</p>

          {state?.tiers.map((t) => (
            <div key={t.tier} className="mt-4 rounded-lg border border-line bg-soft p-3">
              <p className="font-semibold">{t.label}</p>
              <p className="mt-0.5 break-words">
                {t.model} <span className="text-muted">on {t.provider}{t.host ? ` (${t.host})` : ''}</span>
              </p>
              <p className="mt-0.5 text-xs text-muted">
                From {t.source === '.env' ? 'your .env file' : 'a model you added'}
                {t.key_set ? '' : '. Its API key is missing.'}
              </p>
              <label className="mt-2 grid gap-1">
                <span className="text-xs font-semibold text-muted">Use for this</span>
                <select value={t.id ?? ''} disabled={busy !== null} onChange={(event) => choose(t.tier, event.target.value)} className={field}>
                  <option value="">The .env default</option>
                  {state.models.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          ))}
          <p className="mt-3 text-xs text-muted">Your question, the column names and up to 20 rows of a result go to the provider of the model in use. Models you add are checked with one small request first.</p>

          {busy && <p role="status" className="mt-3 font-semibold">{busy}</p>}
          {error && <ErrorCard title="That did not work" message={error} />}

          <details className="mt-4 border-t border-line pt-3">
            <summary className="cursor-pointer font-semibold">Add your own model</summary>
            <form onSubmit={add} className="mt-3 grid gap-3">
              <label className="grid gap-1">
                <span className="font-semibold">Name</span>
                <input required maxLength={40} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="My model" className={field} />
              </label>
              <label className="grid gap-1">
                <span className="font-semibold">Address</span>
                <input required value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} placeholder="https://api.openai.com/v1" spellCheck={false} className={`${field} font-mono text-[0.8125rem]`} />
                <span className="text-xs text-muted">Any OpenAI-compatible address. http://localhost is allowed for a model on this computer.</span>
              </label>
              <label className="grid gap-1">
                <span className="font-semibold">Model id</span>
                <input required value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} placeholder="gpt-4o-mini" spellCheck={false} className={`${field} font-mono text-[0.8125rem]`} />
              </label>
              <label className="grid gap-1">
                <span className="font-semibold">API key</span>
                <input type="password" autoComplete="off" value={form.api_key} onChange={(e) => setForm({ ...form, api_key: e.target.value })} placeholder="Not needed for localhost" className={field} />
                <span className="text-xs text-muted">Kept on this computer in the .prism folder. It is never shown again or sent to the browser.</span>
              </label>
              <button type="submit" disabled={busy !== null} className="min-h-11 cursor-pointer rounded-lg bg-accent px-4 font-bold text-on-accent disabled:cursor-wait disabled:opacity-60">
                Add model
              </button>
            </form>
          </details>

          {state && state.models.length > 0 && (
            <div className="mt-4 border-t border-line pt-3">
              <p className="font-semibold">Models you added</p>
              <ul className="mt-2 grid gap-2">
                {state.models.map((m) => (
                  <li key={m.id} className="flex items-center justify-between gap-3 rounded-lg border border-line p-2">
                    <span className="min-w-0 break-words">
                      {m.name} <span className="text-xs text-muted">{m.model}, key {m.key_hint}</span>
                    </span>
                    <button type="button" disabled={busy !== null} onClick={() => remove(m.id)} className="min-h-11 shrink-0 cursor-pointer rounded-lg border border-line px-3 font-semibold hover:border-accent">
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
