import { useState, type FormEvent } from 'react'
import { SCENES } from '../example'
import { ChatShell, ReplyBubble, UserBubble, submitOnEnter } from './ChatShell'

type Item = { question: string } | { replay: number }

const exampleButton = 'min-h-11 w-full cursor-pointer rounded-lg border border-line bg-card px-4 py-2 text-left font-semibold hover:border-accent'

// The example questions the person can replay. Each one plays a scripted scene in the results panel.
function Examples({ onShow }: { onShow: (scene: number) => void }) {
  return (
    <ul className="mt-3 grid gap-2">
      {SCENES.map((scene, i) => (
        <li key={scene.question}>
          <button type="button" onClick={() => onShow(i)} className={exampleButton}>
            {scene.question}
          </button>
        </li>
      ))}
    </ul>
  )
}

// What follows every reply: the way to open a file, and the examples that can be replayed.
function Next({ onOpenUpload, onShow }: { onOpenUpload: () => void; onShow: (scene: number) => void }) {
  return (
    <>
      <button type="button" onClick={onOpenUpload} className="cta mt-3 min-h-11 cursor-pointer rounded-lg bg-accent px-4 font-bold text-on-accent">
        Open a file
      </button>
      <span className="mt-4 block text-sm text-muted">To see what an answer looks like, replay an example. It uses a demo file, not yours.</span>
      <Examples onShow={onShow} />
    </>
  )
}

// What Prism says to a question typed before any file is open. It never answers: there is no data to answer from.
export function NoFileReply({ onOpenUpload, onShow }: { onOpenUpload: () => void; onShow: (scene: number) => void }) {
  return (
    <ReplyBubble>
      <span className="block">No file is open, so Prism has nothing to answer this from. Open a file first, then ask again.</span>
      <Next onOpenUpload={onOpenUpload} onShow={onShow} />
    </ReplyBubble>
  )
}

// The conversation panel while no file is open. Nothing typed here is sent anywhere.
export function NoFileChat({ onOpenUpload, onShow }: { onOpenUpload: () => void; onShow: (scene: number) => void }) {
  const [text, setText] = useState('')
  const [items, setItems] = useState<Item[]>([])

  const send = (event: FormEvent) => {
    event.preventDefault()
    const question = text.trim()
    if (!question) return
    setItems((before) => [...before, { question }])
    setText('')
  }
  const replay = (scene: number) => {
    setItems((before) => [...before, { replay: scene }])
    onShow(scene)
  }
  const last = items.length - 1

  return (
    <ChatShell
      onSubmit={send}
      input={{ value: text, onChange: (event) => setText(event.target.value), onKeyDown: submitOnEnter, maxLength: 2000, placeholder: 'Ask about your file' }}
      note="No file is open yet, so nothing you type here is sent anywhere."
      action="Ask"
      blocked={!text.trim()}
    >
      {items.length === 0 && (
        <>
          <p className="leading-relaxed text-muted">Open a file, then ask about it here. Meanwhile, replay an example to see what an answer looks like. It uses a demo file, not yours.</p>
          <Examples onShow={replay} />
        </>
      )}
      <div aria-live="polite" className="grid gap-4">
        {items.map((item, i) =>
          'question' in item ? (
            <div key={i}>
              <UserBubble>{item.question}</UserBubble>
              {i === last ? <NoFileReply onOpenUpload={onOpenUpload} onShow={replay} /> : <ReplyBubble>No file was open, so this was not answered.</ReplyBubble>}
            </div>
          ) : (
            <div key={i}>
              <ReplyBubble>
                <span className="block">Replaying the example “{SCENES[item.replay].question}” in the results panel. It uses a demo file, not yours.</span>
                {i === last && <Next onOpenUpload={onOpenUpload} onShow={replay} />}
              </ReplyBubble>
            </div>
          ),
        )}
      </div>
    </ChatShell>
  )
}
