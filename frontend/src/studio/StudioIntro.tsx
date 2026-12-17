import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Pyramid } from '../components/Pyramid'
import { FORM_MS, runHelix } from './helix'

const HOLD = FORM_MS + 150 // ms before the screen may open, so the whole arrival is always seen
const OPEN = 800 // ms the pyramid takes to fly to the header

const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches

// The screen Studio opens behind: a double helix slides in from both sides until it spans the screen,
// then gathers itself into the Prism pyramid of the home screen, which spins from then on. When the
// dashboard is ready the pyramid flies to the top left, onto the mark in the header, while the screen
// fades out around it. Plays once per visit.
export default function StudioIntro({ ready }: { ready: boolean }) {
  const [held, setHeld] = useState(true)
  const [formed, setFormed] = useState(still) // the pyramid is whole and spinning
  const [gone, setGone] = useState(false)
  const mark = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const opening = ready && !held

  useEffect(() => {
    const quiet = still()
    const hold = setTimeout(() => setHeld(false), quiet ? 0 : HOLD)
    const form = setTimeout(() => setFormed(true), FORM_MS)
    const stop = quiet ? undefined : runHelix(canvas.current!, mark.current!)
    return () => {
      clearTimeout(hold)
      clearTimeout(form)
      stop?.()
    }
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
      <canvas ref={canvas} className="intro-helix" aria-hidden />
      <div ref={mark} className="intro-mark" data-formed={formed || undefined} aria-hidden>
        {formed && <Pyramid active={null} onPick={() => {}} />}
      </div>
    </div>
  )
}
