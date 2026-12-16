import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Pyramid } from '../components/Pyramid'

const WAVE = 14 // columns in one full twist of the helix
const COLUMN_PX = 20.8 // one column's width and gap, 1.3rem
const HOLD = 1700 // ms before the screen may open, so the arrival is always seen
const OPEN = 900 // ms the mark takes to fly to the header

const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches

// The screen Studio opens behind: a double helix slides in from both sides until it spans the whole
// screen, and the spinning Prism pyramid of the home screen turns up in the middle of it. When the
// dashboard is ready the helix fades and the pyramid flies to the top left, onto the mark in the header,
// while the screen fades out around it. Plays once per visit.
export default function StudioIntro({ ready }: { ready: boolean }) {
  const [held, setHeld] = useState(true)
  const [gone, setGone] = useState(false)
  const mark = useRef<HTMLDivElement>(null)
  // Enough columns for each strand to reach from its edge of the screen to the middle.
  const [columns] = useState(() => Math.ceil(innerWidth / 2 / COLUMN_PX))
  const opening = ready && !held

  useEffect(() => {
    const t = setTimeout(() => setHeld(false), still() ? 0 : HOLD)
    return () => clearTimeout(t)
  }, [])

  // Measure where the header's mark is and how far this one has to go, before the flight starts.
  useLayoutEffect(() => {
    const target = document.querySelector('[data-logo-mark]')?.getBoundingClientRect()
    const from = mark.current?.getBoundingClientRect()
    if (!opening || !target || !from) return
    mark.current!.style.setProperty('--dx', `${target.left + target.width / 2 - (from.left + from.width / 2)}px`)
    mark.current!.style.setProperty('--dy', `${target.top + target.height / 2 - (from.top + from.height / 2)}px`)
    mark.current!.style.setProperty('--s', `${target.width / from.width}`)
  }, [opening])

  useEffect(() => {
    if (!opening) return
    const t = setTimeout(() => setGone(true), still() ? 0 : OPEN)
    return () => clearTimeout(t)
  }, [opening])

  if (gone) return null
  return (
    <div className="studio-intro" data-phase={opening ? 'open' : 'in'} role="status" aria-label="Opening Prism Studio">
      <div className="intro-cover" />
      <div className="intro-strands" aria-hidden>
        <Strand from={0} count={columns} side="left" />
        <Strand from={columns} count={columns} side="right" />
      </div>
      <div ref={mark} className="intro-mark" aria-hidden>
        <Pyramid active={null} onPick={() => {}} />
      </div>
    </div>
  )
}

function Strand({ from, count, side }: { from: number; count: number; side: 'left' | 'right' }) {
  return (
    <span className={`helix intro-${side}-strand`} style={{ '--n': WAVE } as React.CSSProperties}>
      {Array.from({ length: count }, (_, k) => (
        <span key={k} className="helix-col" style={{ '--i': from + k } as React.CSSProperties}>
          <i className="helix-rung" />
          <i className="helix-dot helix-a" />
          <i className="helix-dot helix-b" />
        </span>
      ))}
    </span>
  )
}
