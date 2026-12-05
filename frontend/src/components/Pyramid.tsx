import { useLayoutEffect, useRef, type CSSProperties } from 'react'

// A four-faced pyramid that spins while idle and unfolds flat, one face per answer part.
// Coordinates are SVG units from the centre of the base: y points down, z towards the viewer.
type Point = [number, number, number]
type Pose = { spin: number; tilt: number; open: number }

const A: Point = [-22, -12.7, 0]
const B: Point = [22, -12.7, 0]
const C: Point = [0, 25.4, 0]
const SLANT = 38.1
const FOLD = Math.PI - Math.acos(1 / 3) // how far a side face turns from flat to closed
const IDLE_TILT = (70 * Math.PI) / 180 // stands the pyramid up, tipped towards the viewer
const SPIN_PER_MS = (2 * Math.PI) / 16000
const EASE_MS = 140

// Indexed like the outputs. Method is the base; the others hinge on one of its edges.
const HINGES: ([Point, Point] | null)[] = [[A, B], null, [B, C], [C, A]]
// How far each part drifts apart once the pyramid is open.
const SHIFTS = [[0, -5], [0, 0], [4.5, 2.5], [-4.5, 2.5]]

function corners(face: number, open: number): Point[] {
  const hinge = HINGES[face]
  if (!hinge) return [A, B, C]
  const [p, q] = hinge
  const x = (p[0] + q[0]) / 2
  const y = (p[1] + q[1]) / 2
  const inradius = Math.hypot(x, y)
  const angle = (1 - open) * FOLD
  const reach = inradius + SLANT * Math.cos(angle)
  return [p, q, [(x / inradius) * reach, (y / inradius) * reach, SLANT * Math.sin(angle)]]
}

function draw(paths: SVGPathElement[], { spin, tilt, open }: Pose) {
  const scale = 1 + 0.45 * (1 - open)
  const faces = paths.map((path, face) => {
    let depth = 0
    const points = corners(face, open).map(([x, y, z]) => {
      const x1 = x * Math.cos(spin) - y * Math.sin(spin)
      const y1 = x * Math.sin(spin) + y * Math.cos(spin)
      const z1 = z - 9 * (1 - open)
      const y2 = y1 * Math.cos(tilt) - z1 * Math.sin(tilt)
      const z2 = y1 * Math.sin(tilt) + z1 * Math.cos(tilt)
      const near = (240 / (240 - z2)) * scale
      depth += z2
      return `${(50 + x1 * near).toFixed(2)} ${(60 - 4.5 * (1 - open) + y2 * near).toFixed(2)}`
    })
    path.setAttribute('d', `M${points.join('L')}Z`)
    return { path, depth }
  })
  // SVG paints in document order, so the farthest face goes first. Move nodes only on a change.
  faces.sort((a, b) => a.depth - b.depth)
  const parent = paths[0].parentNode!
  if (faces.some(({ path }, i) => parent.children[i] !== path)) faces.forEach(({ path }) => parent.append(path))
}

export function Pyramid({ active, onPick }: { active: number | null; onPick: (face: number) => void }) {
  const svg = useRef<SVGSVGElement>(null)
  const paths = useRef<SVGPathElement[]>([])
  const pose = useRef<Pose>({ spin: Math.PI / 6, tilt: IDLE_TILT, open: 0 })
  const moving = useRef(false)
  const isOpen = active !== null

  useLayoutEffect(() => {
    const reduced = matchMedia('(prefers-reduced-motion: reduce)')
    const current = pose.current
    let frame = 0
    let last: number | undefined
    let visible = true

    const step = (now: number) => {
      const elapsed = Math.min(now - (last ?? now), 50)
      last = now
      const ease = 1 - Math.exp(-elapsed / EASE_MS)
      if (isOpen) current.spin += (Math.round(current.spin / (2 * Math.PI)) * 2 * Math.PI - current.spin) * ease
      else current.spin += elapsed * SPIN_PER_MS
      current.tilt += ((isOpen ? 0 : IDLE_TILT) - current.tilt) * ease
      current.open += ((isOpen ? 1 : 0) - current.open) * ease
      const gap = Math.abs((isOpen ? 1 : 0) - current.open)
      moving.current = gap > 0.05
      draw(paths.current, current)
      // Once open and settled nothing changes, so the loop stops.
      if (!isOpen || gap > 0.001) frame = requestAnimationFrame(step)
    }

    const start = () => {
      cancelAnimationFrame(frame)
      last = undefined
      if (reduced.matches) {
        Object.assign(current, { spin: isOpen ? 0 : Math.PI / 6, tilt: isOpen ? 0 : IDLE_TILT, open: isOpen ? 1 : 0 })
        moving.current = false
        draw(paths.current, current)
      } else if (visible) frame = requestAnimationFrame(step)
    }

    draw(paths.current, current)
    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting
      start()
    })
    observer.observe(svg.current!)
    reduced.addEventListener('change', start)
    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
      reduced.removeEventListener('change', start)
    }
  }, [isOpen])

  return (
    <svg ref={svg} viewBox="0 0 100 100" className="prism relative size-24 overflow-visible lg:size-36" aria-hidden>
      <g>
        {[1, 0, 2, 3].map((face) => (
          <path
            key={face}
            ref={(path) => {
              if (path) paths.current[face] = path
            }}
            data-face={face}
            data-on={active === face || undefined}
            className="part cursor-pointer"
            style={{ '--dx': `${SHIFTS[face][0]}px`, '--dy': `${SHIFTS[face][1]}px` } as CSSProperties}
            fill={`var(--series-${face + 1})`}
            fillOpacity="0.9"
            stroke="var(--ink)"
            strokeOpacity="0.45"
            strokeLinejoin="round"
            // Moving the mouse, not a face sliding under it, picks a part.
            onPointerMove={(event) => event.pointerType === 'mouse' && !moving.current && onPick(face)}
            onClick={() => onPick(face)}
          />
        ))}
      </g>
    </svg>
  )
}
