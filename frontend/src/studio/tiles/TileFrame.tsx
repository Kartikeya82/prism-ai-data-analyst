import type { ReactNode } from 'react'
import HowCalculated from '../HowCalculated'
import type { TileResult } from '../types'

// Every tile has the same states: loading (no result yet), failed (with the reason), empty (nothing
// matched), updating, done.
export default function TileFrame({ title, result, updating, children }: { title: string; result?: TileResult; updating?: boolean; children?: ReactNode }) {
  const failed = result?.status === 'failed'
  const empty = result?.empty
  const problems = (result?.checks ?? []).filter((c) => !c.ok)
  return (
    <section className="card flex h-full min-w-0 flex-col p-4" aria-busy={!result || updating || undefined} data-state={!result ? 'loading' : failed ? 'failed' : empty ? 'empty' : updating ? 'updating' : 'done'}>
      <h2 className="text-sm font-semibold break-words">{title}</h2>
      <div className="mt-2 min-h-0 flex-1" style={{ opacity: updating ? 0.5 : 1 }}>
        {!result && <p className="text-sm text-[var(--muted)]">Loading…</p>}
        {failed && (
          <p role="alert" className="text-sm">
            {result?.error}
          </p>
        )}
        {result && !failed && empty && (
          <div className="text-sm">
            <p className="font-medium">{empty.message}</p>
            {empty.active.length > 0 && (
              <ul className="mt-1 list-disc pl-5 text-[var(--muted)]">
                {empty.active.map((a) => (
                  <li key={a}>{a}</li>
                ))}
              </ul>
            )}
          </div>
        )}
        {result && !failed && !empty && children}
      </div>
      {result && !failed && (
        <p className="mt-2 text-xs text-[var(--muted)]">
          {updating ? 'Updating…' : result.level}
          {problems.map((c) => ` · ${c.name}: ${c.detail}`)}
        </p>
      )}
      {result && !failed && !updating && <HowCalculated result={result} />}
    </section>
  )
}
