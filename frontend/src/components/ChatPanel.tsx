import { SCENES } from '../example'
import { T, upTo, type Clock } from '../demo'
import { ChatShell, ReplyBubble, UserBubble } from './ChatShell'

const FOLLOW_UPS = ['Predict whether an order will be returned', 'Find clusters in the data', 'How did each region change by month?', 'Which region has the most returns?']

// The example conversation in the landing page's preview, following the same clock as the results. The real one is LiveChat.
export function ChatPanel({ clock }: { clock: Clock }) {
  const { index, ms, scene } = clock
  const typing = ms < T.sent
  const waiting = ms >= T.sent && ms < T.answer
  return (
    <ChatShell
      onSubmit={(event) => event.preventDefault()}
      input={{ disabled: true, readOnly: true, placeholder: 'Ask a follow-up', value: typing ? upTo(scene.question, ms, 200, 55) : '' }}
      note="An example. Ask in the workspace."
      action="Ask"
      blocked
    >
      {SCENES.slice(0, index).map((earlier) => (
        <div key={earlier.question}>
          <UserBubble>{earlier.question}</UserBubble>
          <ReplyBubble>{earlier.reply}</ReplyBubble>
        </div>
      ))}
      {!typing && <UserBubble>{scene.question}</UserBubble>}
      {waiting && (
        <ReplyBubble>
          <span className="demo-dots" aria-label="Working">
            <i />
            <i />
            <i />
          </span>
        </ReplyBubble>
      )}
      {ms >= T.answer && <ReplyBubble>{upTo(scene.reply, ms, T.answer, 16)}</ReplyBubble>}
      {ms >= T.answer + 2400 && (
        <>
          <h3 className="mt-8 font-semibold">Follow-up ideas</h3>
          <ul className="mt-3 list-disc space-y-2 pl-4 text-muted">
            {FOLLOW_UPS.filter((q) => q !== scene.question && !SCENES.slice(0, index + 1).some((s) => s.question === q)).map((question) => (
              <li key={question}>{question}</li>
            ))}
          </ul>
        </>
      )}
    </ChatShell>
  )
}
