import { COLUMNS } from '../example'

export function DataRail() {
  return (
    <aside aria-labelledby="data-heading" className="flex flex-col p-2 lg:order-first lg:min-h-0">
      <h2 id="data-heading" className="font-semibold">
        Your data
      </h2>
      <div className="card mt-3 p-3">
        <p className="font-semibold break-all">retail_sales.csv</p>
        <p className="mt-1 text-sm text-muted">50,000 rows, 11 columns</p>
        <p className="text-sm text-muted">Demo file, shown as an example</p>
      </div>
      <ul className="mt-3 flex-1 text-sm lg:overflow-y-auto">
        {COLUMNS.map(([name, type]) => (
          <li key={name} className="flex justify-between gap-3 rounded-md px-2 py-1.5 hover:bg-card">
            <span className="break-all">{name}</span>
            <span className="text-muted">{type}</span>
          </li>
        ))}
      </ul>
      <button
        type="button"
        disabled
        className="mt-3 cursor-not-allowed rounded-lg border border-line px-4 py-2.5 text-sm font-semibold text-muted"
      >
        Load a file
      </button>
      <p className="mt-2 text-center text-xs text-muted">File loading is not built yet.</p>
    </aside>
  )
}
