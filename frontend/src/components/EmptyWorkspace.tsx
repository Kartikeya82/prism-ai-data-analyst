import { ConnectionForm } from './ConnectionForm'
import { FileUpload, type Dataset } from './FileUpload'

// `key` is where the opening's rays land.
const PARTS = [
  { key: 'finding', name: 'Finding', text: 'The result in plain language.' },
  { key: 'method', name: 'Method', text: 'What was run, and why.' },
  { key: 'query', name: 'Query', text: 'The code behind the result.' },
  { key: 'check', name: 'Check', text: 'What has been verified.' },
]

export function EmptyWorkspace({ onLoad }: { onLoad: (dataset: Dataset) => void }) {
  return (
    <section aria-label="Results" data-land-clip className="@container flex min-h-[calc(100dvh-7rem)] min-w-0 flex-col rounded-xl border border-line bg-soft p-4 sm:p-6 lg:min-h-0 lg:overflow-y-auto">
      <div className="my-auto w-full py-6">
        <h2 className="text-center text-lg font-semibold">Load a file, then ask about it.</h2>
        <div className="mx-auto max-w-xs">
          <FileUpload again={false} onLoad={onLoad} />
          <ConnectionForm onOpen={onLoad} />
        </div>
      </div>
      {/* Kept low, clear of the opening's prism, so its rays fan down to them. */}
      <div>
        <p className="text-sm text-muted">Every answer has four parts.</p>
        <dl className="mt-3 grid grid-cols-2 gap-3 @2xl:grid-cols-4">
          {PARTS.map((part) => (
            <div key={part.key} data-land={part.key} className="card p-4">
              <dt className="font-semibold">{part.name}</dt>
              <dd className="mt-1 text-sm text-muted">{part.text}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  )
}
