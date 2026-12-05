import { useRef, useState, type ChangeEvent } from 'react'

export type ColumnType = 'numeric' | 'categorical' | 'datetime' | 'boolean'

export type Schema = {
  columns: { name: string; type: ColumnType; null_count: number }[]
  row_count: number
  file_size: number
}

export type Dataset = {
  dataset_id: string
  name: string
  schema: Schema
  preview: { columns: string[]; rows: unknown[][] }
}

const MAX_BYTES = 200 * 1024 * 1024

// Resolves with the response body, or throws a sentence that can be shown to the user.
async function request(url: string, init?: RequestInit) {
  const response = await fetch(url, init).catch(() => null)
  const body = await response?.json().catch(() => null)
  if (response?.ok && body) return body
  throw new Error(body?.detail ?? 'The backend did not respond. Start it with: uvicorn backend.main:app --reload')
}

export function FileUpload({ again, explain = true, onLoad }: { again: boolean; explain?: boolean; onLoad: (dataset: Dataset) => void }) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<{ name: string; message: string } | null>(null)

  const load = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = '' // so that the same file can be chosen again
    if (!file) return
    setError(null)
    // Checked here too: a refusal in the middle of a large upload often arrives as a network error.
    if (file.size > MAX_BYTES) return setError({ name: file.name, message: 'The file is over the 200 MB limit.' })
    setBusy(file.name)
    try {
      const body = new FormData()
      body.append('file', file)
      const uploaded = await request('/datasets/upload', { method: 'POST', body })
      const preview = await request(`/datasets/${uploaded.dataset_id}/preview`)
      onLoad({ ...uploaded, preview })
    } catch (failure) {
      setError({ name: file.name, message: (failure as Error).message })
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="mt-3">
      <input ref={input} type="file" accept=".csv,.xlsx,.parquet,.json" onChange={load} hidden />
      <button
        type="button"
        disabled={busy !== null}
        onClick={() => input.current?.click()}
        className="cta min-h-11 w-full cursor-pointer rounded-lg border border-line bg-card px-4 text-sm font-semibold disabled:cursor-wait disabled:text-muted"
      >
        {again ? 'Load another file' : 'Load a file'}
      </button>
      <p aria-live="polite" className="mt-2 text-center text-xs break-words text-muted">
        {busy ? `Reading ${busy}…` : explain && 'CSV, Excel (.xlsx), Parquet or JSON, up to 200 MB. Copied to .prism/ in the project folder, nowhere else.'}
      </p>
      {error && (
        <div role="alert" className="card mt-2 max-h-40 overflow-y-auto p-3 text-xs leading-relaxed break-words">
          <p className="font-bold">Couldn’t load {error.name}</p>
          <p className="mt-1 text-muted">{error.message}</p>
        </div>
      )}
    </div>
  )
}
