import type { Answer } from './components/AnswerView'
import type { Dataset } from './components/FileUpload'

export type Turn = { question: string; finding?: string; error?: string; answer?: Answer }
export type Chat = { id: string; dataset: Dataset; turns: Turn[]; updated: number }

const KEY = 'prism-chats-v1'
const MAX_CHATS = 30
const MAX_BYTES = 3_500_000 // browsers allow about 5 MB per site

// Kept in this browser only. Charts are left out, as they are large, and so is the report link,
// which stops working when the backend restarts.
const slim = (answer: Answer): Answer => ({
  ...answer,
  charts: [],
  report_url: undefined,
  sections: answer.sections?.map((section) => ({ ...section, charts: [] })),
})

const settled = (turn: Turn) => turn.finding !== undefined || turn.error !== undefined

export function loadChats(): Chat[] {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(saved) ? saved.filter((chat) => chat?.id && chat.dataset && Array.isArray(chat.turns)) : []
  } catch {
    return []
  }
}

export function saveChats(chats: Chat[]) {
  const kept = chats
    .map((chat) => ({ ...chat, turns: chat.turns.filter(settled).map((turn) => (turn.answer ? { ...turn, answer: slim(turn.answer) } : turn)) }))
    .filter((chat) => chat.turns.length > 0)
    .sort((a, b) => b.updated - a.updated)
    .slice(0, MAX_CHATS)
  try {
    while (kept.length && JSON.stringify(kept).length > MAX_BYTES) kept.pop() // the oldest go first
    localStorage.setItem(KEY, JSON.stringify(kept))
  } catch {
    // Storage is full or blocked: the chats simply are not kept.
  }
}

export const chatTitle = (chat: Chat) => chat.turns[0]?.question ?? chat.dataset.name
export const lastAnswer = (chat: Chat | undefined) => chat?.turns.findLast((turn) => turn.answer)?.answer ?? null
