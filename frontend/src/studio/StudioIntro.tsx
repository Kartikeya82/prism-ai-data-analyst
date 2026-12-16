import { useEffect, useState } from 'react'

const COLUMNS = 14 // two strands, half arriving from each side
const HOLD = 1700 // ms before the screen may open, so the arrival is always seen
const OPEN = 800 // ms the two halves take to part

const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches

// The screen Studio opens behind: a double helix comes in from both sides and meets in the middle,
// turns into the Prism mark, and when the dashboard is ready the mark splits along its centre line and
// the two halves of the screen part with it. Plays once per visit.
export default function StudioIntro({ ready }: { ready: boolean }) {
  const [held, setHeld] = useState(true)
  const [gone, setGone] = useState(false)
  const opening = ready && !held

  useEffect(() => {
    const t = setTimeout(() => setHeld(false), still() ? 0 : HOLD)
    return () => clearTimeout(t)
  }, [])
  useEffect(() => {
    if (!opening) return
    const t = setTimeout(() => setGone(true), still() ? 0 : OPEN)
    return () => clearTimeout(t)
  }, [opening])

  const phase = opening ? 'open' : 'in'
  if (gone) return null
  return (
    <div className="studio-intro" data-phase={phase} role="status" aria-label="Opening Prism Studio">
      <div className="intro-half intro-left">
        <svg viewBox="0 0 16 32" className="intro-mark" aria-hidden>
          <path d="M16 3 2 28h14Z" fill="var(--series-3)" />
        </svg>
      </div>
      <div className="intro-half intro-right">
        <svg viewBox="16 0 16 32" className="intro-mark" aria-hidden>
          <path d="M16 3 30 28H16Z" fill="var(--series-2)" />
        </svg>
      </div>
      <div className="intro-strands" aria-hidden>
        <Strand from={0} side="left" />
        <Strand from={COLUMNS / 2} side="right" />
      </div>
    </div>
  )
}

function Strand({ from, side }: { from: number; side: 'left' | 'right' }) {
  return (
    <span className={`helix intro-${side}-strand`} style={{ '--n': COLUMNS } as React.CSSProperties}>
      {Array.from({ length: COLUMNS / 2 }, (_, k) => (
        <span key={k} className="helix-col" style={{ '--i': from + k } as React.CSSProperties}>
          <i className="helix-rung" />
          <i className="helix-dot helix-a" />
          <i className="helix-dot helix-b" />
        </span>
      ))}
    </span>
  )
}
