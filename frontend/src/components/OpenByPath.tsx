import { useState, type FormEvent } from 'react'
import { postJson } from '../api'
import { ErrorCard } from './ErrorCard'
import { openLoaded, type Dataset } from './FileUpload'

// A Parquet file too big to upload is used where it is: only its footer is read.
export function OpenByPath({ onOpen }: { onOpen: (dataset: Dataset) => void }) {
  const [path, setPath] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const open = async (event: FormEvent) => {
    event.preventDefault()
    setError(null)
    setBusy(true)
    try {
      onOpen(await openLoaded(await postJson('/datasets/register', { path: path.trim() })))
    } catch (failure) {
      setError((failure as Error).message)
    }
    setBusy(false)
  }

  return (
    <section aria-labelledby="path-heading" className="card p-5 text-left text-sm">
      <h3 id="path-heading" className="text-lg font-semibold">
        Open a big Parquet file
      </h3>
      <p className="mt-1 text-muted">Too large to upload? Use it where it is: nothing is copied or loaded, only its footer is read. Questions run on Spark when the file would not fit in memory.</p>
      <form onSubmit={open} className="mt-4 grid gap-3">
        <label className="grid gap-1.5">
          <span className="font-semibold">Path to the .parquet file</span>
          <input
            value={path}
            onChange={(event) => setPath(event.target.value)}
            placeholder="D:\data\orders.parquet"
            spellCheck={false}
            autoComplete="off"
            className="min-h-11 w-full rounded-lg border border-line bg-soft px-3 font-mono text-[0.8125rem] text-ink placeholder:text-muted"
          />
          <span className="text-xs text-muted">The full path on this computer.</span>
        </label>
        <button type="submit" disabled={busy || !path.trim()} className="min-h-11 cursor-pointer rounded-lg bg-accent px-4 font-bold text-on-accent disabled:cursor-not-allowed disabled:opacity-60">
          {busy ? 'Reading the footer…' : 'Open where it is'}
        </button>
      </form>
      {error && <ErrorCard title="Couldn’t open that file" message={error} />}
    </section>
  )
}
