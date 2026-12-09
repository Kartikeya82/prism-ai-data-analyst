import { request } from './api'
import type { Answer } from './components/AnswerView'
import type { Dataset } from './components/FileUpload'

export type Turn = { question: string; finding?: string; error?: string; suggestion?: string; declined?: boolean; answer?: Answer }
export type Chat = { id: string; dataset: Dataset; turns: Turn[]; updated: number }
export type Summary = { id: string; updated: number; title: string; source: string; questions: number }

const json = { 'Content-Type': 'application/json' }

// Chats are kept by the backend, in Prism's own folder on this computer.
export const listChats = (query = ''): Promise<Summary[]> => request(`/chats?q=${encodeURIComponent(query)}`).then((body) => body.chats)
export const getChat = (id: string): Promise<Chat> => request(`/chats/${id}`)
export const deleteChat = (id: string) => request(`/chats/${id}`, { method: 'DELETE' })

const settled = (turn: Turn) => turn.finding !== undefined || turn.error !== undefined
export const hasAnswers = (chat: Chat) => chat.turns.some(settled)

// A question still being answered is not saved, and neither is the report link, which stops
// working when the backend restarts.
export const saveChat = (chat: Chat) =>
  request(`/chats/${chat.id}`, {
    method: 'PUT',
    headers: json,
    body: JSON.stringify({ ...chat, turns: chat.turns.filter(settled).map((turn) => (turn.answer ? { ...turn, answer: { ...turn.answer, report_url: undefined } } : turn)) }),
  })

export const lastAnswer = (chat: Chat | undefined) => chat?.turns.findLast((turn) => turn.answer)?.answer ?? null

// Chats an earlier version kept in this browser are moved to the backend once.
export async function moveOldChats() {
  const old = localStorage.getItem('prism-chats-v1')
  if (!old) return
  try {
    for (const chat of JSON.parse(old) as Chat[]) await saveChat(chat)
    localStorage.removeItem('prism-chats-v1')
  } catch {
    // The backend is not running: they stay where they are, to be moved next time.
  }
}
