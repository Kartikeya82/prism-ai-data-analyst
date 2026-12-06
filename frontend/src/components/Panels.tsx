import { useEffect, useState } from 'react'
import { lastAnswer, loadChats, saveChats, type Chat, type Turn } from '../chats'
import { AnswerView } from './AnswerView'
import { ChatHistory } from './ChatHistory'
import { ChatPanel } from './ChatPanel'
import { DataPreview } from './DataPreview'
import { DataRail } from './DataRail'
import { EmptyWorkspace } from './EmptyWorkspace'
import type { Dataset } from './FileUpload'
import { LiveChat } from './LiveChat'
import { Workspace } from './Workspace'

// `live` is the real workspace: a list of chats on the left, empty until a file is loaded.
// Otherwise the panels are the landing page's preview and show the example.
export function Panels({ live = false }: { live?: boolean }) {
  const [chats, setChats] = useState<Chat[]>(() => (live ? loadChats() : []))
  const [activeId, setActiveId] = useState<string | null>(null)
  const active = chats.find((chat) => chat.id === activeId)
  const answer = lastAnswer(active)

  useEffect(() => {
    if (live) saveChats(chats)
  }, [live, chats])

  // Leaving a chat that was never asked anything drops it, so the list holds only real chats.
  const select = (id: string | null) => {
    setChats((before) => before.filter((chat) => chat.id === id || chat.turns.length > 0))
    setActiveId(id)
  }
  const start = (dataset: Dataset) => {
    const chat: Chat = { id: crypto.randomUUID(), dataset, turns: [], updated: Date.now() }
    setChats((before) => [chat, ...before.filter((c) => c.turns.length > 0)])
    setActiveId(chat.id)
  }
  const remove = (id: string) => {
    setChats((before) => before.filter((chat) => chat.id !== id))
    if (id === activeId) setActiveId(null)
  }
  const update = (id: string, change: (before: Turn[]) => Turn[]) =>
    setChats((before) => before.map((chat) => (chat.id === id ? { ...chat, turns: change(chat.turns), updated: Date.now() } : chat)))

  return (
    <div className="flex flex-1 flex-col gap-3 rounded-2xl border border-line bg-frame p-3 lg:grid lg:min-h-0 lg:grid-cols-[13rem_minmax(0,1fr)_18rem] xl:grid-cols-[15rem_minmax(0,1fr)_22rem]">
      {active ? (
        <DataPreview key={active.id} dataset={active.dataset}>
          {answer && <AnswerView answer={answer} />}
        </DataPreview>
      ) : live ? (
        <EmptyWorkspace onLoad={start} />
      ) : (
        <Workspace />
      )}
      {live ? (
        <LiveChat key={`chat-${active?.id}`} chatId={active?.id} dataset={active?.dataset} turns={active?.turns ?? []} onTurns={(change) => active && update(active.id, change)} />
      ) : (
        <ChatPanel />
      )}
      {live ? <ChatHistory chats={chats} activeId={activeId} onSelect={select} onDelete={remove} /> : <DataRail dataset={null} />}
    </div>
  )
}
