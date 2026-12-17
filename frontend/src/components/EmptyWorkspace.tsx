import type { RefObject } from 'react'
import type { Clock } from '../demo'
import { ConnectionForm } from './ConnectionForm'
import { FileUpload, type Dataset } from './FileUpload'
import { OpenByPath } from './OpenByPath'
import { Workspace } from './Workspace'

// `key` is where the opening's rays land.
const PARTS = [
  { key: 'finding', name: 'Finding', text: 'The result in plain language.' },
  { key: 'method', name: 'Method', text: 'What was run, and why.' },
  { key: 'query', name: 'Query', text: 'The code behind the result.' },
  { key: 'check', name: 'Check', text: 'What has been verified.' },
]

const divider = 'my-5 flex items-center gap-3 text-sm text-muted before:h-px before:flex-1 before:bg-line after:h-px after:flex-1 after:bg-line'

// While no file is open: the ways to open one, and a looping example of what an answer looks like.
// The example is scripted and never touches the person's data; it is removed when a file is opened.
export function EmptyWorkspace({ onLoad, clock, uploadRef }: { onLoad: (dataset: Dataset) => void; clock: Clock; uploadRef: RefObject<HTMLInputElement | null> }) {
  return (
    <section aria-label="Results" data-land-clip className="@container flex min-h-[calc(100dvh-7rem)] min-w-0 flex-col rounded-xl border border-line bg-soft p-4 sm:p-6 lg:min-h-0 lg:overflow-y-auto">
      <div className="w-full">
        <h2 className="text-center text-lg font-semibold">Load a file, then ask about it.</h2>
        <div className="mx-auto max-w-xs">
          <FileUpload again={false} onLoad={onLoad} inputRef={uploadRef} />
        </div>
      </div>
      <section aria-labelledby="example-heading" className="mt-6 rounded-xl border border-line p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <h3 id="example-heading" className="rounded-md bg-ink px-2 py-0.5 text-xs font-semibold text-card">
            Example
          </h3>
          <p className="text-sm text-muted">Scripted, from the demo file retail_sales.csv. It is not your data, and it goes away when you open a file.</p>
        </div>
        <div className="mt-4">
          <Workspace clock={clock} embedded />
        </div>
      </section>
      <div className="mx-auto mt-2 w-full max-w-md">
        <p className={divider}>or</p>
        <ConnectionForm onOpen={onLoad} />
        <p className={divider}>or</p>
        <OpenByPath onOpen={onLoad} />
      </div>
      {/* Kept low, clear of the opening's prism, so its rays fan down to them. */}
      <div className="mt-6">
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
