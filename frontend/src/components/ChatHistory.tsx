import type { ReactNode } from 'react'
import type { Summary } from '../chats'

const when = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

// The left rail of the workspace: earlier conversations, kept by the backend on this computer.
export function ChatHistory({ chats, activeId, query, onQuery, onSelect, onDelete, children }: { chats: Summary[]; activeId: string | null; query: string; onQuery: (text: string) => void; onSelect: (id: string | null) => void; onDelete: (id: string) => void; children?: ReactNode }) {
  return (
    <aside aria-labelledby="chats-heading" className="flex flex-col p-2 lg:order-first lg:min-h-0 lg:overflow-hidden">
      <h2 id="chats-heading" className="font-semibold">
        Chats
      </h2>
      <button type="button" onClick={() => onSelect(null)} aria-current={activeId === null || undefined} className="cta mt-3 grid min-h-11 cursor-pointer place-items-center rounded-lg border border-line bg-card px-4 text-sm font-semibold aria-[current]:border-accent">
        New chat
      </button>
      <label className="mt-3 block">
        <span className="sr-only">Search chats</span>
        <input type="search" value={query} onChange={(event) => onQuery(event.target.value)} placeholder="Search chats" maxLength={200} className="min-h-11 w-full rounded-lg border border-line bg-soft px-3 text-sm" />
      </label>
      <ul className="mt-3 grid min-h-24 flex-1 content-start gap-2 overflow-y-auto">
        {chats.map((chat) => (
          <li key={chat.id} className={`flex items-stretch rounded-lg border ${chat.id === activeId ? 'border-accent bg-card' : 'border-transparent hover:border-line hover:bg-card'}`}>
            <button type="button" onClick={() => onSelect(chat.id)} aria-current={chat.id === activeId || undefined} className="min-w-0 flex-1 cursor-pointer rounded-lg px-3 py-2 text-left">
              <span className="line-clamp-2 text-sm font-semibold break-words">{chat.title}</span>
              <span className="mt-0.5 block truncate text-xs text-muted">{chat.source}</span>
              <span className="block text-xs text-muted">
                {when.format(chat.updated)}, {chat.questions} {chat.questions === 1 ? 'question' : 'questions'}
              </span>
            </button>
            <button type="button" onClick={() => onDelete(chat.id)} aria-label={`Delete chat: ${chat.title}`} className="grid min-w-11 cursor-pointer place-items-center rounded-lg text-muted hover:text-ink focus-visible:text-ink">
              <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
                <path d="M4 4l8 8M12 4l-8 8" strokeLinecap="round" />
              </svg>
            </button>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-muted">{chats.length ? 'Kept on this computer, in the .prism folder.' : query ? 'No chat matches.' : 'Your chats appear here once you ask a question.'}</p>
      {children && <div className="mt-3 shrink-0 divide-y divide-line border-t border-line lg:max-h-[55%] lg:overflow-y-auto">{children}</div>}
    </aside>
  )
}
