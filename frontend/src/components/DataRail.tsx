import { COLUMNS } from '../example'
import { fileSize } from '../format'
import { markOpening } from '../opening'
import { ConnectionForm } from './ConnectionForm'
import { FileUpload, type Dataset } from './FileUpload'
import { SchemaTable } from './SchemaTable'

const count = new Intl.NumberFormat('en-US')

// Without `onLoad` this is the preview on the landing page, which cannot load files itself.
export function DataRail({ dataset, onLoad }: { dataset: Dataset | null; onLoad?: (dataset: Dataset) => void }) {
  return (
    <aside aria-labelledby="data-heading" className="flex flex-col p-2 lg:order-first lg:min-h-0 lg:overflow-y-auto">
      <h2 id="data-heading" className="font-semibold">
        Your data
      </h2>
      <div className="card mt-3 p-3">
        {dataset ? (
          <>
            <p className="font-semibold break-all">{dataset.name}</p>
            <p className="mt-1 text-sm text-muted">
              {count.format(dataset.schema.row_count)} rows, {dataset.schema.columns.length} columns
            </p>
            <p className="text-sm break-all text-muted">{dataset.database ? `Table in ${dataset.database.name}` : fileSize(dataset.schema.file_size)}</p>
          </>
        ) : onLoad ? (
          <p className="text-sm text-muted">No file loaded</p>
        ) : (
          <>
            <p className="font-semibold break-all">retail_sales.csv</p>
            <p className="mt-1 text-sm text-muted">50,000 rows, 11 columns</p>
            <p className="text-sm text-muted">Demo file, shown as an example</p>
          </>
        )}
      </div>
      <div className="mt-3 flex-1 lg:min-h-40 lg:overflow-y-auto">
        {dataset && <SchemaTable schema={dataset.schema} />}
        {!onLoad && (
          <ul className="text-sm">
            {COLUMNS.map(([name, type]) => (
              <li key={name} className="flex justify-between gap-3 rounded-md px-2 py-1.5 hover:bg-card">
                <span className="break-all">{name}</span>
                <span className="text-muted">{type}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      {/* While nothing is loaded, the only file control is the one in the centre. */}
      {onLoad ? (
        dataset && <FileUpload again onLoad={onLoad} />
      ) : (
        <a href="/app" onClick={markOpening} className="cta mt-3 grid min-h-11 place-items-center rounded-lg border border-line bg-card px-4 text-sm font-semibold">
          Load a file
        </a>
      )}
      {onLoad && <ConnectionForm onOpen={onLoad} />}
    </aside>
  )
}
