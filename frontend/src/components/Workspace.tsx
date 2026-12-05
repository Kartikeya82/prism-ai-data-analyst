import { useState } from 'react'
import { BlankRecord, ExampleRecord } from './AnswerRecord'

export function Workspace() {
  const [showExample, setShowExample] = useState(false)

  return (
    <main className="p-4 sm:p-8 lg:overflow-y-auto">
      <div className="mx-auto max-w-4xl">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="text-2xl font-bold tracking-tight">Workspace</h2>
            <p className="mt-1 max-w-[60ch] text-sm text-muted">
              Load a CSV, Excel, Parquet or JSON file to see its columns, a preview and your
              answers. Files stay on this computer. File loading is not built yet.
            </p>
          </div>
          <div className="flex gap-3">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setShowExample((shown) => !shown)}
            >
              {showExample ? 'Show the blank record' : 'Show an example answer'}
            </button>
            <button type="button" disabled className="btn-primary">
              Load a file
            </button>
          </div>
        </div>
        <div className="mt-8 mb-2" aria-live="polite">
          {showExample ? <ExampleRecord /> : <BlankRecord />}
        </div>
      </div>
    </main>
  )
}
