import { useCallback, useEffect, useRef, useState } from 'react'
import { useDemo } from '../demo'
import { request, postJson } from '../api'
import { deleteChat, getChat, hasAnswers, lastAnswer, listChats, moveOldChats, saveChat, type Chat, type Summary, type Turn } from '../chats'
import { AnswerView } from './AnswerView'
import { ChatHistory } from './ChatHistory'
import { CombinePanel, type Applied } from './CombinePanel'
import { DataPreview } from './DataPreview'
import { DataRail } from './DataRail'
import { EmptyWorkspace } from './EmptyWorkspace'
import type { Dataset } from './FileUpload'
import { LiveChat, sessionOf } from './LiveChat'
import { NoFileChat } from './NoFileChat'
import { Preview } from './Preview'
import { SourcesPanel } from './SourcesPanel'
import { StreamPanel } from './StreamPanel'

// The workspace before any file is open: the example in the results, and a chat that can only point to it.
// It owns the example's clock, so that the chat can replay a scene, and it is removed once a file is open.
function NoFile({ onLoad }: { onLoad: (dataset: Dataset) => void }) {
  const clock = useDemo()
  const upload = useRef<HTMLInputElement>(null)
  return (
    <>
      <EmptyWorkspace onLoad={onLoad} clock={clock} uploadRef={upload} />
      <NoFileChat onOpenUpload={() => upload.current?.click()} onShow={clock.show} />
    </>
  )
}

// `live` is the real workspace: a list of chats on the left, and the example until a file is loaded.
// Otherwise the panels are the landing page's preview and show the example.
export function Panels({ live = false, wanted = null, onDataset }: { live?: boolean; wanted?: { answer: string } | null; onDataset?: (id: string | null) => void }) {
  const [opened, setOpened] = useState<Record<string, Chat>>({}) // the chats worked on or opened in this visit
  const [summaries, setSummaries] = useState<Summary[]>([])
  const [query, setQuery] = useState('')
  const [activeId, setActiveId] = useState<string | null>(null)
  const saved = useRef(new Map<string, number>()) // the `updated` of each chat as last saved
  const active = activeId ? opened[activeId] : undefined
  const [pinned, setPinned] = useState<string | null>(null) // an earlier answer opened from the Runs panel
  const answer = active?.turns.find((turn) => pinned && turn.answer?.answer_id === pinned)?.answer ?? lastAnswer(active)

  const datasetId = active?.dataset.dataset_id ?? null
  useEffect(() => onDataset?.(datasetId), [datasetId, onDataset])

  const refresh = useCallback((text: string) => listChats(text).then(setSummaries, () => {}), [])

  useEffect(() => {
    if (!live) return
    const timer = setTimeout(() => moveOldChats().then(() => refresh(query)), query ? 200 : 0)
    return () => clearTimeout(timer)
  }, [live, query, refresh])

  // Each chat is saved shortly after it changes.
  useEffect(() => {
    if (!live) return
    const timers = Object.values(opened)
      .filter((chat) => hasAnswers(chat) && saved.current.get(chat.id) !== chat.updated)
      .map((chat) =>
        setTimeout(() => {
          saved.current.set(chat.id, chat.updated)
          saveChat(chat).then(() => refresh(query), () => saved.current.delete(chat.id))
        }, 400),
      )
    return () => timers.forEach(clearTimeout)
  }, [live, opened, query, refresh])

  const select = (id: string | null) => {
    if (id === null || opened[id]) return setActiveId(id)
    getChat(id).then((chat) => {
      saved.current.set(chat.id, chat.updated)
      setOpened((before) => ({ ...before, [chat.id]: chat }))
      setActiveId(chat.id)
    }, () => refresh(query))
  }
  // A run picked in the header: open its chat and show that answer.
  useEffect(() => {
    if (!wanted) return
    request(`/chats/answer/${wanted.answer}`).then(async ({ chat_id }: { chat_id: string }) => {
      const chat = await getChat(chat_id)
      setOpened((before) => {
        if (before[chat.id]) return before
        saved.current.set(chat.id, chat.updated)
        return { ...before, [chat.id]: chat }
      })
      setActiveId(chat.id)
      setPinned(wanted.answer)
    }, () => {})
  }, [wanted])

  const start = (dataset: Dataset) => {
    const chat: Chat = { id: crypto.randomUUID(), dataset, turns: [], updated: Date.now() }
    setOpened((before) => ({ ...before, [chat.id]: chat }))
    setActiveId(chat.id)
  }
  const remove = (id: string) => {
    deleteChat(id).then(() => refresh(query), () => refresh(query))
    setOpened((before) => Object.fromEntries(Object.entries(before).filter(([key]) => key !== id)))
    if (id === activeId) setActiveId(null)
  }
  const update = (id: string, change: (before: Turn[]) => Turn[]) => {
    setPinned(null) // a new question brings the newest answer back
    setOpened((before) => (before[id] ? { ...before, [id]: { ...before[id], turns: change(before[id].turns), updated: Date.now() } } : before))
  }

  // A new version or a combined table replaces the chat's data from then on.
  const adopt = async (chat: Chat, question: string, response: Applied) => {
    const { dataset_id, name, schema } = response.dataset
    const preview = await request(`/datasets/${dataset_id}/preview`)
    setPinned(null)
    setOpened((before) => ({
      ...before,
      [chat.id]: { ...before[chat.id], dataset: { dataset_id, name, schema, preview }, turns: [...before[chat.id].turns, { question, finding: response.finding, answer: { ...response, question } }], updated: Date.now() },
    }))
  }

  // Applies the ticked cleaning steps.
  const applyCleaning = async (chat: Chat, planId: string, approved: string[]) => {
    const session = sessionOf(chat.id)
    if (!session) throw new Error('This plan has expired. Ask for it again.')
    const question = `Apply ${approved.length} step${approved.length === 1 ? '' : 's'}`
    await adopt(chat, question, await postJson(`/sessions/${session}/cleaning/${planId}`, { approved }))
  }

  return (
    <div className="flex flex-1 flex-col gap-3 rounded-2xl border border-line bg-frame p-3 lg:grid lg:min-h-0 lg:grid-cols-[13rem_minmax(0,1fr)_18rem] xl:grid-cols-[15rem_minmax(0,1fr)_22rem]">
      {active ? (
        <DataPreview key={active.id} dataset={active.dataset} tools={active.dataset.dataset_id && <CombinePanel key={active.dataset.dataset_id} chat={active} onOpen={start} onApplied={(question, response) => adopt(active, question, response)} />}>
          {answer && <AnswerView answer={answer} onApply={(planId, approved) => applyCleaning(active, planId, approved)} />}
        </DataPreview>
      ) : live ? (
        <NoFile onLoad={start} />
      ) : null}
      {live && active ? (
        <LiveChat key={`chat-${active?.id}`} chatId={active?.id} dataset={active?.dataset} turns={active?.turns ?? []} onTurns={(change) => active && update(active.id, change)} />
      ) : null}
      {!live && <Preview />}
      {live ? <ChatHistory chats={summaries} activeId={activeId} query={query} onQuery={setQuery} onSelect={select} onDelete={remove}>
          <SourcesPanel onOpen={start} />
          <StreamPanel onOpen={start} />
        </ChatHistory> : <DataRail dataset={null} />}
    </div>
  )
}
