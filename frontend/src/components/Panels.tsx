import { useState } from 'react'
import { AnswerView, type Answer } from './AnswerView'
import { ChatPanel } from './ChatPanel'
import { DataPreview } from './DataPreview'
import { DataRail } from './DataRail'
import { EmptyWorkspace } from './EmptyWorkspace'
import { datasetKey, type Dataset } from './FileUpload'
import { LiveChat } from './LiveChat'
import { Workspace } from './Workspace'

// `live` is the real workspace, empty until a file is loaded. Otherwise the panels are the
// landing page's preview and show the example.
export function Panels({ live = false }: { live?: boolean }) {
  const [dataset, setDataset] = useState<Dataset | null>(null)
  // Tagged with its data, so a late reply about a previous file or table is never shown over a new one.
  const [answered, setAnswered] = useState<{ key: string; answer: Answer } | null>(null)
  const key = dataset ? datasetKey(dataset) : undefined
  const answer = answered && answered.key === key ? answered.answer : null

  return (
    <div className="flex flex-1 flex-col gap-3 rounded-2xl border border-line bg-frame p-3 lg:grid lg:min-h-0 lg:grid-cols-[13rem_minmax(0,1fr)_18rem] xl:grid-cols-[15rem_minmax(0,1fr)_22rem]">
      {dataset ? (
        <DataPreview key={key} dataset={dataset}>
          {answer && <AnswerView answer={answer} />}
        </DataPreview>
      ) : live ? (
        <EmptyWorkspace onLoad={setDataset} />
      ) : (
        <Workspace />
      )}
      {live ? (
        <LiveChat key={`chat-${key}`} dataset={dataset ?? undefined} onAnswer={(next) => key && setAnswered({ key, answer: next })} />
      ) : (
        <ChatPanel />
      )}
      <DataRail dataset={dataset} onLoad={live ? setDataset : undefined} />
    </div>
  )
}
