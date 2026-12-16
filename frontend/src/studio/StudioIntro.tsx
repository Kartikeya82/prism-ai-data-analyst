import { useEffect, useLayoutEffect, useRef, useState } from 'react'

const COLUMNS = 14 // two strands, half arriving from each side
const HOLD = 1700 // ms before the screen may open, so the arrival is always seen
const OPEN = 900 // ms the mark takes to fly to the header

const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches

// The screen Studio opens behind: a double helix comes in from both sides and meets in the middle and
// turns into the Prism mark. When the dashboard is ready the mark flies to the top left, onto the mark in
// the header (as on the home screen), while the screen fades out around it. Plays once per visit.
export default function StudioIntro({ ready }: { ready: boolean }) {
  const [held, setHeld] = useState(true)
  const [gone, setGone] = useState(false)
  const mark = useRef<SVGSVGElement>(null)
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
      <svg ref={mark} viewBox="0 0 32 32" className="intro-mark" aria-hidden>
        <path d="M16 3 30 28H16Z" fill="var(--series-2)" />
        <path d="M16 3 2 28h14Z" fill="var(--series-3)" />
      </svg>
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
