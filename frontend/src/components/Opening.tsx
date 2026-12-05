import { useEffect, useRef } from 'react'

// Shown over the workspace when someone arrives from the landing page: "your question" and
// "your data" draw towards each other, weave into a double helix, and spiral away.
const LENGTH_MS = 3500
const SKIP_TO_MS = 3200

const clamp = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)
const ease = (t: number) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2)
// Eased progress of the stretch of time between `from` and `to`.
const during = (t: number, from: number, to: number) => ease(clamp((t - from) / (to - from), 0, 1))
const line = (points: number[][]) => `M${points.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join('L')}`

export function Opening({ onDone }: { onDone: () => void }) {
  const root = useRef<HTMLDivElement>(null)
  const skip = useRef<() => void>(() => {})

  useEffect(() => {
    const element = root.current!
    const part = <T extends Element>(name: string) => element.querySelector<T & ElementCSSInlineStyle>(`[data-part=${name}]`)!
    const [back, svg, group, rungs, words, progress] = ['back', 'svg', 'group', 'rungs', 'words', 'progress'].map((name) => part(name))
    const strands = [part('question'), part('data')]
    const dots = [part('question-dot'), part('data-dot')]
    const labels = [part('question-label'), part('data-label')]
    let start = performance.now()
    let frame = 0

    const draw = (now: number) => {
      const t = now - start
      if (t >= LENGTH_MS) return onDone()
      const width = innerWidth
      const height = innerHeight
      const half = width / 2
      const wave = (2 * Math.PI) / clamp(width / 3.2, 130, 360)
      const amplitude = clamp(Math.min(width, height) * 0.09, 26, 72)
      const radius = 0.42 * Math.min(width, height)
      const phase = (2 * Math.PI * 0.8 * t) / 1000
      const inset = half - 28
      // The question's head runs left to right; the data's head mirrors it.
      const head = t < 1400 ? -inset * (1 - during(t, 300, 1400)) : half * during(t, 1400, 2000)
      const taper = 1 - during(t, 1400, 1700)
      const spiral = during(t, 2300, 2800)
      const dive = clamp((t - 2600) / 600, 0, 1)

      const point = (strand: number, x: number) => {
        const side = strand === 0 ? 1 : -1
        const near = clamp(Math.abs(x - side * head) / (Math.PI / wave), 0, 1)
        const pinned = 1 - taper * (1 - near * near * (3 - 2 * near))
        const y = side * amplitude * Math.sin(wave * x - phase) * pinned
        const u = (x + half) / width
        const turn = 5 * Math.PI * u + phase + strand * Math.PI
        return [x + (radius * u * Math.cos(turn) - x) * spiral, y + (radius * u * Math.sin(turn) - y) * spiral]
      }

      strands.forEach((path, strand) => {
        const from = strand === 0 ? -half : -head
        const to = strand === 0 ? head : half
        const points = []
        for (let x = from; x < to; x += 3) points.push(point(strand, x))
        points.push(point(strand, to))
        path.setAttribute('d', line(points))
      })

      let links = ''
      const gap = Math.PI / wave / 2
      for (let x = -half + gap; x < half; x += gap) if (x < head && x > -head) links += line([point(0, x), point(1, x)])
      rungs.setAttribute('d', links || 'M0 0')
      rungs.style.opacity = String(0.8 * during(t, 1500, 2000) * (1 - spiral))

      dots.forEach((dot, strand) => {
        const [x, y] = point(strand, strand === 0 ? head : -head)
        dot.setAttribute('cx', String(x))
        dot.setAttribute('cy', String(y))
        dot.style.opacity = String(during(t, 0, 300) * (1 - spiral))
      })
      labels.forEach((label, strand) => {
        const x = strand === 0 ? Math.max(head, -half + 16) : Math.min(-head, half - 16)
        label.setAttribute('x', String(x))
        label.setAttribute('y', String(strand === 0 ? -amplitude - 18 : amplitude + 30))
        // Anchored by the outer end near an edge and centred past it, so neither is cut off.
        label.setAttribute('text-anchor', Math.abs(x) > half - 70 ? (x < 0 ? 'start' : 'end') : 'middle')
        label.style.opacity = String(during(t, 100, 400) * (1 - during(t, 1150, 1400)))
      })

      svg.setAttribute('viewBox', `${-half} ${-height / 2} ${width} ${height}`)
      group.setAttribute('transform', `scale(${1 + 7 * ease(dive) ** 2})`)
      group.style.opacity = String(1 - dive)
      words.style.bottom = `calc(50% + ${amplitude + 32}px)`
      words.style.opacity = String(during(t, 1500, 1900) * (1 - during(t, 2300, 2600)))
      words.style.translate = `0 ${14 * (1 - during(t, 1500, 1900))}px`
      // A hole opens in the backdrop and the workspace shows through it.
      const hole = 80 * ease(dive)
      back.style.maskImage = hole ? `radial-gradient(circle, transparent ${hole}vmax, #000 ${hole * 1.25}vmax)` : 'none'
      progress.style.scale = `${t / LENGTH_MS} 1`
      element.style.opacity = String(1 - during(t, SKIP_TO_MS, LENGTH_MS))
      frame = requestAnimationFrame(draw)
    }

    skip.current = () => {
      start = Math.min(start, performance.now() - SKIP_TO_MS)
    }
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && skip.current()
    // Coming back to a page frozen mid-animation: just show the workspace.
    const onShow = (event: PageTransitionEvent) => event.persisted && onDone()
    addEventListener('keydown', onKey)
    addEventListener('pageshow', onShow)
    element.querySelector('button')!.focus({ preventScroll: true })
    draw(performance.now())
    return () => {
      cancelAnimationFrame(frame)
      removeEventListener('keydown', onKey)
      removeEventListener('pageshow', onShow)
    }
  }, [onDone])

  return (
    <div ref={root} className="opening fixed inset-0 z-50 overflow-hidden" role="dialog" aria-modal="true" aria-label="Opening the workspace">
      <div data-part="back" className="opening-back absolute inset-0" />
      <svg data-part="svg" className="absolute inset-0 size-full" fill="none" aria-hidden>
        <g data-part="group">
          <path data-part="rungs" stroke="var(--muted)" strokeOpacity="0.35" />
          <path data-part="question" stroke="var(--accent)" strokeWidth="2" />
          <path data-part="data" stroke="var(--series-3)" strokeWidth="2" />
          <circle data-part="question-dot" className="opening-dot" r="8" fill="var(--accent)" />
          <circle data-part="data-dot" className="opening-dot" r="8" fill="var(--series-3)" />
          <text data-part="question-label" className="fill-muted font-mono text-xs">your question</text>
          <text data-part="data-label" className="fill-muted font-mono text-xs">your data</text>
        </g>
      </svg>
      <p data-part="words" className="absolute inset-x-0 mx-auto max-w-[18ch] px-4 text-center font-display text-[clamp(1.6rem,5vw,2.75rem)] leading-tight text-balance italic opacity-0">
        Where your question meets your data.
      </p>
      <button type="button" onClick={() => skip.current()} className="cta absolute top-4 right-4 min-h-11 cursor-pointer rounded-lg border border-line bg-card px-4 text-sm font-semibold">
        Skip intro
      </button>
      <div data-part="progress" className="absolute inset-x-0 bottom-0 h-0.5 origin-left bg-accent" />
    </div>
  )
}
