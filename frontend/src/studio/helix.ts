import { outlineSegments } from '../components/Pyramid'

// The Studio intro's double helix, drawn on a canvas so that it can do what CSS cannot: slide in from both
// sides until it spans the screen, twist while it waits, then gather every dot onto the edges of the Prism
// pyramid, which takes over at FORM_MS.
const SPACING = 20.8 // px between columns
const WAVE = 14 // columns in one full twist
const TWIST_MS = 2400
const SLIDE_MS = 1100
const GATHER_AT = 1300
const GATHER_MS = 550
const STAGGER_MS = 350 // the middle gathers first, the edges last
const FADE_MS = 300
export const FORM_MS = GATHER_AT + STAGGER_MS + GATHER_MS // the pyramid is whole

const clamp = (v: number, low: number, high: number) => Math.min(Math.max(v, low), high)
const outQuart = (u: number) => 1 - (1 - u) ** 4
const inOut = (u: number) => (u < 0.5 ? 4 * u ** 3 : 1 - (-2 * u + 2) ** 3 / 2)

// Runs until the helix has faded; returns a function that stops it early.
export function runHelix(canvas: HTMLCanvasElement, mark: HTMLElement): () => void {
  const ctx = canvas.getContext('2d')!
  const css = getComputedStyle(document.documentElement)
  const colour = (name: string) => css.getPropertyValue(name).trim()
  const strands = [colour('--accent'), colour('--series-3')]
  const rung = colour('--line')
  let W = 0
  let H = 0
  let columns = 0
  let targets: [number, number][] = []

  const setup = () => {
    const dpr = devicePixelRatio || 1
    W = innerWidth
    H = innerHeight
    canvas.width = W * dpr
    canvas.height = H * dpr
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    columns = Math.floor(W / SPACING) + 2
    // The pyramid's edges on the screen, and one place on them for every dot, left to right.
    const box = mark.getBoundingClientRect()
    const unit = box.width / 100
    const lift = -0.1 * box.height // the pyramid is drawn a little low in its box, and lifted
    const edges = outlineSegments().map(([p, q]) => [
      [box.left + p[0] * unit, box.top + p[1] * unit + lift],
      [box.left + q[0] * unit, box.top + q[1] * unit + lift],
    ])
    const lengths = edges.map(([p, q]) => Math.hypot(q[0] - p[0], q[1] - p[1]))
    const total = lengths.reduce((a, b) => a + b, 0)
    const dots = columns * 2
    targets = Array.from({ length: dots }, (_, i) => {
      let along = ((i + 0.5) / dots) * total
      let e = 0
      while (e < edges.length - 1 && along > lengths[e]) along -= lengths[e++]
      const [p, q] = edges[e]
      const f = along / lengths[e]
      return [p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f] as [number, number]
    }).sort((a, b) => a[0] - b[0] || a[1] - b[1])
  }

  let frame = 0
  let start: number | undefined
  const draw = (now: number) => {
    start ??= now
    const t = now - start
    if (t > FORM_MS + FADE_MS) {
      ctx.clearRect(0, 0, W, H)
      return
    }
    canvas.style.opacity = String(1 - clamp((t - FORM_MS) / FADE_MS, 0, 1))
    ctx.clearRect(0, 0, W, H)
    const x0 = (W - (columns - 1) * SPACING) / 2
    const amplitude = clamp(H * 0.14, 32, 96)
    const slide = (1 - outQuart(clamp(t / SLIDE_MS, 0, 1))) * (W / 2)
    const cx = W / 2
    const cy = H / 2

    ctx.strokeStyle = rung
    for (let j = 0; j < columns; j++) {
      const home = x0 + j * SPACING
      const x = home + (j < columns / 2 ? -slide : slide)
      const phase = 2 * Math.PI * (j / WAVE - t / TWIST_MS)
      const gathered = inOut(clamp((t - GATHER_AT - (STAGGER_MS * Math.abs(home - cx)) / cx) / GATHER_MS, 0, 1))
      const sin = Math.sin(phase)
      const cos = Math.cos(phase)
      ctx.globalAlpha = 0.45 * Math.abs(sin) * (1 - gathered)
      ctx.beginPath()
      ctx.moveTo(x, cy - amplitude * sin)
      ctx.lineTo(x, cy + amplitude * sin)
      ctx.stroke()
      for (const k of [0, 1]) {
        const sign = k ? -1 : 1
        const near = (sign * cos + 1) / 2
        const [tx, ty] = targets[2 * j + k]
        const px = x + (tx - x) * gathered
        const py = cy + sign * amplitude * sin + (ty - (cy + sign * amplitude * sin)) * gathered
        const radius = 3.2 + 3 * near
        ctx.globalAlpha = 0.35 + 0.65 * near + (1 - (0.35 + 0.65 * near)) * gathered
        ctx.fillStyle = gathered > 0.5 ? strands[0] : strands[k]
        ctx.beginPath()
        ctx.arc(px, py, radius + (2.4 - radius) * gathered, 0, 2 * Math.PI)
        ctx.fill()
      }
    }
    frame = requestAnimationFrame(draw)
  }

  setup()
  addEventListener('resize', setup)
  frame = requestAnimationFrame(draw)
  return () => {
    cancelAnimationFrame(frame)
    removeEventListener('resize', setup)
  }
}
