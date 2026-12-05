import { useEffect, useId, useRef } from 'react'
import { QUESTION } from '../example'

// Shown over the workspace when someone arrives from the landing page: the example question
// goes into a prism as light, splits into the four parts of an answer, and each ray lands on
// the part of the real workspace that it names.
const LENGTH_MS = 3000
const SKIP_TO_MS = 2650
// `key` matches a data-land attribute in the workspace.
const TARGETS = [
  { key: 'finding', name: 'Finding' },
  { key: 'method', name: 'Method' },
  { key: 'query', name: 'Query · SQL tab' },
  { key: 'check', name: 'Check' },
]

const clamp = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)
const ease = (t: number) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2)
// Eased progress of the stretch of time between `from` and `to`.
const during = (t: number, from: number, to: number) => ease(clamp((t - from) / (to - from), 0, 1))

// Where a part of the workspace can be seen right now, or where its ray should point if it can't.
function locate(key: string, index: number) {
  const element = document.querySelector(`[data-land=${key}]`)!
  const box = element.getBoundingClientRect()
  const clip = element.closest('[data-land-clip]')!.getBoundingClientRect()
  const left = Math.max(box.left - 6, 2)
  const right = Math.min(box.right + 6, innerWidth - 2)
  const top = Math.max(box.top - 6, clip.top, 2)
  const bottom = Math.min(box.bottom + 6, clip.bottom, innerHeight - 2)
  if (bottom - top >= 24) return { seen: true, x: left, y: top, width: right - left, height: bottom - top }
  const above = box.top < innerHeight / 2
  return { seen: false, x: (innerWidth * (index + 1)) / 5, y: above ? 26 : innerHeight - 26, width: 0, height: 0, above }
}

export function Opening({ onDone }: { onDone: () => void }) {
  const root = useRef<HTMLDivElement>(null)
  const skip = useRef<() => void>(() => {})
  const id = useId()

  useEffect(() => {
    const element = root.current!
    const all = (name: string) => [...element.querySelectorAll<SVGElement & HTMLElement>(`[data-part=${name}]`)]
    const one = (name: string) => all(name)[0]
    let start = performance.now()
    let frame = 0

    // Draws a stroke from nothing to complete; the path declares pathLength="1".
    const trace = (path: Element, amount: number) => {
      path.setAttribute('stroke-dashoffset', String(1 - amount))
      path.setAttribute('visibility', amount > 0 ? 'visible' : 'hidden')
    }

    const draw = (now: number) => {
      const t = now - start
      if (t >= LENGTH_MS) return onDone()
      const width = innerWidth
      const height = innerHeight
      const size = clamp(Math.min(width, height) * 0.14, 48, 112)
      const wide = width >= 640
      const x = wide ? width / 2 : width - size / 2 - 24
      const y = height * (wide ? 0.5 : 0.56)
      const from = Math.max(16, x - 420)
      const fading = 1 - during(t, 2000, 2400)

      const question = one('question')
      question.style.left = `${from}px`
      question.style.bottom = `${height - y + 12}px`
      question.style.maxWidth = `${x - size * 0.7 - from}px`
      question.style.opacity = String(during(t, 0, 150))
      // Typed in from the left, then poured out of the left into the beam.
      question.style.clipPath = `inset(0 ${100 * (1 - during(t, 150, 700))}% 0 ${100 * during(t, 850, 1250)}%)`

      const beam = one('beam')
      beam.setAttribute('d', `M${from} ${y}H${x - size * 0.29}`)
      trace(beam, during(t, 800, 1250))
      beam.style.opacity = String(fading)

      const prism = one('prism')
      prism.setAttribute('d', `M${x} ${y - size / 2}L${x + size * 0.58} ${y + size / 2}H${x - size * 0.58}Z`)
      trace(prism, during(t, 450, 950))
      prism.style.opacity = String(fading)
      prism.style.fillOpacity = String(during(t, 700, 950) * (0.16 + 0.5 * during(t, 1200, 1300) * (1 - during(t, 1300, 1550))))
      const glow = one('glow')
      glow.setAttribute('cx', String(x))
      glow.setAttribute('cy', String(y))
      glow.setAttribute('r', String(size * 3.5))
      glow.style.opacity = String(during(t, 500, 1300) * fading)

      const gone = 1 - during(t, 2550, 2850)
      TARGETS.forEach((target, i) => {
        const at = locate(target.key, i)
        const core = all('core')[i] as unknown as SVGPathElement
        // Leaves the prism steeply and arrives upright at the corner where the outline begins.
        // A ray to something above the prism stops at its lower edge, so it never crosses the text.
        const end = at.seen && at.y + at.height < y ? at.y + at.height : at.y
        const d = `M${x} ${y}C${x + (at.x - x) * 0.12} ${y + (end - y) * 0.55} ${at.x} ${end - (end - y) * 0.4} ${at.x} ${end}`
        const travelled = during(t, 1350 + i * 90, 1800 + i * 90)
        for (const path of [core, all('halo')[i]]) {
          path.setAttribute('d', d)
          trace(path, travelled)
        }
        const head = core.getPointAtLength(travelled * core.getTotalLength())
        const dot = all('head')[i]
        dot.setAttribute('cx', String(head.x))
        dot.setAttribute('cy', String(head.y))
        dot.style.opacity = travelled > 0 && travelled < 1 ? '1' : '0'
        all('ray')[i].style.opacity = String(gone)

        for (const rect of [all('outline')[i], all('hole')[i]]) {
          rect.setAttribute('x', String(at.x))
          rect.setAttribute('y', String(at.y))
          rect.setAttribute('width', String(at.width))
          rect.setAttribute('height', String(at.height))
        }
        trace(all('outline')[i], at.seen ? during(t, 1850 + i * 90, 2300 + i * 90) : 0)
        all('hole')[i].setAttribute('fill-opacity', String(during(t, 2300, 2650)))

        const label = all('label')[i]
        label.textContent = at.seen ? target.name : `${target.name.split(' ')[0]}, ${at.above ? 'above' : 'below'}`
        label.setAttribute('x', String(at.seen ? at.x + 12 : at.x))
        label.setAttribute('y', String(at.seen ? Math.max(at.y - 7, 14) : at.y + (at.above ? 18 : -10)))
        label.setAttribute('text-anchor', at.seen ? 'start' : 'middle')
        label.style.opacity = String(during(t, 1750 + i * 90, 2000 + i * 90) * gone)
      })

      one('progress').style.scale = `${t / LENGTH_MS} 1`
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
    <div ref={root} className="fixed inset-0 z-50 overflow-hidden" role="dialog" aria-modal="true" aria-label="Opening the workspace">
      <svg className="absolute inset-0 size-full" fill="none" aria-hidden>
        <defs>
          {/* Black areas of the mask are holes in the backdrop, where the workspace shows through. */}
          <mask id={`${id}holes`} maskUnits="userSpaceOnUse" x="0" y="0" width="100%" height="100%">
            <rect width="100%" height="100%" fill="white" />
            {TARGETS.map((target) => (
              <rect key={target.key} data-part="hole" rx="12" fill="black" fillOpacity="0" />
            ))}
          </mask>
          <radialGradient id={`${id}glow`}>
            <stop offset="0" style={{ stopColor: 'var(--accent)', stopOpacity: 0.22 }} />
            <stop offset="1" style={{ stopColor: 'var(--accent)', stopOpacity: 0 }} />
          </radialGradient>
        </defs>
        <rect width="100%" height="100%" fill="var(--page)" mask={`url(#${id}holes)`} />
        <circle data-part="glow" fill={`url(#${id}glow)`} />
        <path data-part="beam" pathLength="1" strokeDasharray="1" stroke="var(--ink)" strokeWidth="2" />
        {TARGETS.map((target, i) => (
          <g key={target.key} style={{ color: `var(--series-${i + 1})` }}>
            <g data-part="ray" className="opening-ray" stroke="currentColor">
              <path data-part="halo" pathLength="1" strokeDasharray="1" strokeWidth="9" strokeOpacity="0.2" />
              <path data-part="core" pathLength="1" strokeDasharray="1" strokeWidth="2" />
              <circle data-part="head" r="4" fill="currentColor" />
            </g>
            <rect data-part="outline" rx="12" pathLength="1" strokeDasharray="1" stroke="currentColor" strokeWidth="2" />
            <text data-part="label" fill="var(--ink)" className="font-mono text-xs font-semibold" />
          </g>
        ))}
        <path data-part="prism" pathLength="1" strokeDasharray="1" stroke="var(--ink)" strokeOpacity="0.7" strokeWidth="1.5" strokeLinejoin="round" fill="var(--accent)" />
      </svg>
      <p data-part="question" className="absolute font-mono text-sm opacity-0">
        <span className="block font-sans text-xs text-muted">Example question</span>
        {QUESTION}
      </p>
      <button type="button" onClick={() => skip.current()} className="cta absolute top-4 right-4 min-h-11 cursor-pointer rounded-lg border border-line bg-card px-4 text-sm font-semibold">
        Skip intro
      </button>
      <div data-part="progress" className="absolute inset-x-0 bottom-0 h-0.5 origin-left bg-accent" />
    </div>
  )
}
