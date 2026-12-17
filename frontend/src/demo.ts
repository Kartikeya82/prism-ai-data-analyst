import { useEffect, useState } from 'react'
import { SCENES } from './example'

// When things happen in one scene, in milliseconds. The picture is a pure function of this clock.
export const T = {
  typed: 1800, // the question has been typed
  sent: 2200, // and sent
  steps: [2200, 2900, 3600], // the three working steps start
  answer: 4300, // the answer starts to appear
  table: 9800,
  sql: 12300,
  end: 15200,
}
const TICK = 50

export type Clock = { index: number; ms: number; scene: (typeof SCENES)[number]; set: (paused: boolean) => void; show: (index: number) => void }

export const upTo = (text: string, ms: number, from: number, perChar: number) =>
  text.slice(0, Math.max(0, Math.min(text.length, Math.floor((ms - from) / perChar))))

export const progress = (ms: number, from: number, length: number) => {
  const t = Math.min(1, Math.max(0, (ms - from) / length))
  return 1 - (1 - t) ** 3 // eases out
}

const still = () => typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches

// A looping, scripted example of the workspace. With reduced motion it stays on the finished first scene.
// `show` starts a scene from its beginning (or, with reduced motion, shows its finished frame).
export function useDemo(): Clock {
  const [time, setTime] = useState(() => (still() ? T.sql - 1 : 0))
  const [paused, setPaused] = useState(false)
  useEffect(() => {
    if (paused || still()) return
    const id = setInterval(() => {
      if (!document.hidden) setTime((t) => t + TICK)
    }, TICK)
    return () => clearInterval(id)
  }, [paused])
  const index = Math.floor(time / T.end) % SCENES.length
  const show = (scene: number) => setTime(scene * T.end + (still() ? T.sql - 1 : 0))
  return { index, ms: time % T.end, scene: SCENES[index], set: setPaused, show }
}
