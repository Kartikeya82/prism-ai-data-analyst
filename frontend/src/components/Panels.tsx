import { useState } from 'react'
import { ChatPanel } from './ChatPanel'
import { DataPreview } from './DataPreview'
import { DataRail } from './DataRail'
import type { Dataset } from './FileUpload'
import { Workspace } from './Workspace'

// `live` is the real workspace; otherwise the panels only ever show the example.
export function Panels({ live = false }: { live?: boolean }) {
  const [dataset, setDataset] = useState<Dataset | null>(null)

  return (
    <div className="flex flex-1 flex-col gap-3 rounded-2xl border border-line bg-frame p-3 lg:grid lg:min-h-0 lg:grid-cols-[13rem_minmax(0,1fr)_18rem] xl:grid-cols-[15rem_minmax(0,1fr)_22rem]">
      {dataset ? <DataPreview key={dataset.dataset_id} dataset={dataset} /> : <Workspace />}
      <ChatPanel loaded={dataset?.name} />
      <DataRail dataset={dataset} onLoad={live ? setDataset : undefined} />
    </div>
  )
}
