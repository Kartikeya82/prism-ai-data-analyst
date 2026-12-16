import type { TileResult } from './types'

// What a person needs to trust a number: how it was worked out, which checks ran and what each said,
// and the query itself.
const MEANING: Record<string, string> = {
  Verified: 'The numbers were worked out a second way, on separate code, and agreed.',
  'Query checked': 'The numbers passed the checks that apply, but were not recounted a second way.',
  'Spec checked': 'The dashboard definition was checked; no check applies to these numbers.',
  'Check failed': 'A check disagreed with the numbers. Do not rely on them.',
}

export default function HowCalculated({ result }: { result: TileResult }) {
  return (
    <details className="mt-1 text-xs">
      <summary className="cursor-pointer text-[var(--muted)]">How this is calculated</summary>
      <dl className="mt-1 grid gap-1">
        {result.method && (
          <div>
            <dt className="font-medium">Method</dt>
            <dd>{result.method}</dd>
          </div>
        )}
        <div>
          <dt className="font-medium">{result.level}</dt>
          <dd>{MEANING[result.level] ?? ''}</dd>
        </div>
        <div>
          <dt className="font-medium">Checks that ran</dt>
          <dd>
            {result.checks.length === 0 ? (
              'None apply to this tile.'
            ) : (
              <ul className="list-disc pl-5">
                {result.checks.map((c) => (
                  <li key={c.name}>
                    {c.ok ? 'Passed' : 'Failed'}: {c.name}. {c.detail}
                  </li>
                ))}
              </ul>
            )}
          </dd>
        </div>
        {result.sql && (
          <div>
            <dt className="font-medium">Query</dt>
            <dd>
              <code className="block break-all whitespace-pre-wrap">{result.sql}</code>
            </dd>
          </div>
        )}
        {result.engine && (
          <div>
            <dt className="font-medium">Data</dt>
            <dd>
              Run on {result.engine}, data version {result.dataset_version}.
            </dd>
          </div>
        )}
      </dl>
    </details>
  )
}
