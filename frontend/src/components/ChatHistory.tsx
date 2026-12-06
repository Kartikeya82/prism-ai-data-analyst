import { chatTitle, type Chat } from '../chats'

const when = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

// The left rail of the workspace: earlier conversations, kept in this browser.
export function ChatHistory({ chats, activeId, onSelect, onDelete }: { chats: Chat[]; activeId: string | null; onSelect: (id: string | null) => void; onDelete: (id: string) => void }) {
  const kept = chats.filter((chat) => chat.turns.length > 0).sort((a, b) => b.updated - a.updated)
  return (
    <aside aria-labelledby="chats-heading" className="flex flex-col p-2 lg:order-first lg:min-h-0 lg:overflow-y-auto">
      <h2 id="chats-heading" className="font-semibold">
        Chats
      </h2>
      <button type="button" onClick={() => onSelect(null)} aria-current={activeId === null || undefined} className="cta mt-3 grid min-h-11 cursor-pointer place-items-center rounded-lg border border-line bg-card px-4 text-sm font-semibold aria-[current]:border-accent">
        New chat
      </button>
      <ul className="mt-3 grid flex-1 content-start gap-2 lg:min-h-40 lg:overflow-y-auto">
        {kept.map((chat) => (
          <li key={chat.id} className={`group flex items-stretch rounded-lg border ${chat.id === activeId ? 'border-accent bg-card' : 'border-transparent hover:border-line hover:bg-card'}`}>
            <button type="button" onClick={() => onSelect(chat.id)} aria-current={chat.id === activeId || undefined} className="min-w-0 flex-1 cursor-pointer rounded-lg px-3 py-2 text-left">
              <span className="line-clamp-2 text-sm font-semibold break-words">{chatTitle(chat)}</span>
              <span className="mt-0.5 block truncate text-xs text-muted">{chat.dataset.database ? chat.dataset.database.table : chat.dataset.name}</span>
              <span className="block text-xs text-muted">
                {when.format(chat.updated)}, {chat.turns.length} {chat.turns.length === 1 ? 'question' : 'questions'}
              </span>
            </button>
            <button type="button" onClick={() => onDelete(chat.id)} aria-label={`Delete chat: ${chatTitle(chat)}`} className="grid min-w-11 cursor-pointer place-items-center rounded-lg text-muted hover:text-ink focus-visible:text-ink">
              <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
                <path d="M4 4l8 8M12 4l-8 8" strokeLinecap="round" />
              </svg>
            </button>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-muted">{kept.length ? 'Kept in this browser only. Charts are drawn again when you ask again.' : 'Your chats appear here once you ask a question.'}</p>
    </aside>
  )
}
