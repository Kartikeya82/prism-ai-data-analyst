import { COLUMNS } from '../example'

export function DataRail() {
  return (
    <aside aria-labelledby="data-heading" className="on-frame flex flex-col p-3 text-white lg:order-first lg:min-h-0 lg:pt-14">
      <h2 id="data-heading" className="text-lg font-semibold">
        Your data
      </h2>
      <div className="mt-3 rounded-2xl bg-black/20 p-4">
        <p className="font-semibold break-all">retail_sales.csv</p>
        <p className="mt-1 text-sm">50,000 rows, 11 columns</p>
        <p className="mt-1 text-sm">Demo file, shown as an example</p>
      </div>
      <ul className="mt-4 flex-1 text-sm lg:overflow-y-auto">
        {COLUMNS.map(([name, type]) => (
          <li key={name} className="flex justify-between gap-3 rounded-lg px-2 py-1.5 hover:bg-black/20">
            <span className="break-all">{name}</span>
            <span>{type}</span>
          </li>
        ))}
      </ul>
      <button
        type="button"
        disabled
        className="mt-4 cursor-not-allowed rounded-full bg-white px-4 py-2.5 text-sm font-bold text-[#17233f]"
      >
        Load a file
      </button>
      <p className="mt-2 text-center text-xs">File loading is not built yet.</p>
    </aside>
  )
}
