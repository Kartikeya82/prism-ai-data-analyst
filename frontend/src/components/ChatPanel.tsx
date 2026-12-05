import { QUESTION, REGIONS, millions } from '../example'
import { ChatShell, ReplyBubble, UserBubble } from './ChatShell'

const FOLLOW_UPS = [
  'Split West by product category',
  'How did each region change by month?',
  'Which region has the most returns?',
]

// The example conversation in the landing page's preview. The real one is LiveChat.
export function ChatPanel() {
  return (
    <ChatShell
      onSubmit={(event) => event.preventDefault()}
      input={{ disabled: true, placeholder: 'Ask a follow-up' }}
      note="An example. Ask in the workspace."
      action="Ask"
      blocked
    >
      <UserBubble>{QUESTION}</UserBubble>
      <ReplyBubble>
        {REGIONS[0].name} has the highest revenue at {millions(REGIONS[0].revenue)}. The chart, method and query are in the workspace.
      </ReplyBubble>
      <h3 className="mt-8 font-semibold">Follow-up ideas</h3>
      <ul className="mt-3 list-disc space-y-2 pl-4 text-muted">
        {FOLLOW_UPS.map((question) => (
          <li key={question}>{question}</li>
        ))}
      </ul>
    </ChatShell>
  )
}
