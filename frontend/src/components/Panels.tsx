import { ChatPanel } from './ChatPanel'
import { DataRail } from './DataRail'
import { Workspace } from './Workspace'

export function Panels() {
  return (
    <div className="flex flex-1 flex-col gap-3 rounded-2xl border border-line bg-frame p-3 lg:grid lg:min-h-0 lg:grid-cols-[13rem_minmax(0,1fr)_18rem] xl:grid-cols-[15rem_minmax(0,1fr)_22rem]">
      <Workspace />
      <ChatPanel />
      <DataRail />
    </div>
  )
}
