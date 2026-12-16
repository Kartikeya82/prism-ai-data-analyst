import { useLayoutEffect, useRef, type CSSProperties } from 'react'

// A four-faced pyramid that spins while idle and unfolds flat, one face per answer part.
// Each unfolded face then rises into a small spinning pyramid of its own.
// Coordinates are SVG units from the centre of the base: y points down, z towards the viewer.
type Point = [number, number, number]
type Pose = { spin: number; tilt: number; open: number; rise: number; spins: number[]; sizes: number[] }

const A: Point = [-22, -12.7, 0]
const B: Point = [22, -12.7, 0]
const C: Point = [0, 25.4, 0]
const SLANT = 38.1
const FOLD = Math.PI - Math.acos(1 / 3) // how far a side face turns from flat to closed
const IDLE_TILT = (70 * Math.PI) / 180 // stands the pyramid up, tipped towards the viewer
const SPIN_PER_MS = (2 * Math.PI) / 16000
const EASE_MS = 140
const SIZE = 0.64 // a small pyramid's edge, as a share of the big one's
const CHOSEN_SIZE = 0.94
const PARTS = [0, 1, 2, 3]

// Indexed like the outputs. Method is the base; the others hinge on one of its edges.
const HINGES: ([Point, Point] | null)[] = [[A, B], null, [B, C], [C, A]]
// How far each part drifts apart once the pyramid is open.
const SHIFTS = [[0, -9], [0, 0], [8, 5], [-8, 5]]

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

// Turns a point about the vertical axis, tips it, and applies a mild perspective.
function project([x, y, z]: Point, spin: number, tilt: number) {
  const x1 = x * Math.cos(spin) - y * Math.sin(spin)
  const y1 = x * Math.sin(spin) + y * Math.cos(spin)
  const y2 = y1 * Math.cos(tilt) - z * Math.sin(tilt)
  const z2 = y1 * Math.sin(tilt) + z * Math.cos(tilt)
  const near = 240 / (240 - z2)
  return { x: x1 * near, y: y2 * near, depth: z2 }
}

const mean = (values: number[]) => values.reduce((sum, value) => sum + value, 0) / values.length

// The closed pyramid, moved so that it turns about its own centre.
const SOLID = PARTS.map((face) => corners(face, 0))
const CENTRE = [0, 1, 2].map((axis) => mean(SOLID.flat().map((point) => point[axis])))
const MINI = SOLID.map((face) => face.map((point) => point.map((v, axis) => v - CENTRE[axis]) as Point))
// Where each flat part's middle is, in viewBox units.
const MIDDLES = PARTS.map((part) => [0, 1].map((axis) => [50, 60][axis] + mean(corners(part, 1).map((point) => point[axis]))))

// The six edges of the closed pyramid as it first stands, in viewBox units: what the Studio intro's helix
// gathers into. Uses the same pose and placement as draw() at its start.
export function outlineSegments(): [number, number][][] {
  const apex = corners(0, 0)[2]
  const at = ([x, y, z]: Point): [number, number] => {
    const point = project([x, y, z - 9], Math.PI / 6, IDLE_TILT)
    return [50 + point.x * 1.45, 55.5 + point.y * 1.45]
  }
  const corner = [A, B, C, apex].map(at)
  return [[0, 1], [0, 2], [1, 2], [0, 3], [1, 3], [2, 3]].map(([i, j]) => [corner[i], corner[j]])
}

const outline = (points: number[][]) => `M${points.map(([x, y]) => `${x.toFixed(2)} ${y.toFixed(2)}`).join('L')}Z`

// SVG paints in document order, so nodes are moved only when that order changes.
function reorder(nodes: Element[]) {
  const parent = nodes[0].parentNode!
  const current = [...parent.children].filter((child) => nodes.includes(child))
  if (nodes.some((node, i) => current[i] !== node)) nodes.forEach((node) => parent.append(node))
}

function draw(faces: SVGPathElement[][], pose: Pose, chosen: number | null) {
  const { spin, tilt, open, rise, spins, sizes } = pose
  const scale = 1 + 0.45 * (1 - open)
  const parts = PARTS.map((part) => {
    // This part's triangle on the big pyramid, folded or flat.
    const flat = corners(part, open).map(([x, y, z]) => {
      const point = project([x, y, z - 9 * (1 - open)], spin, tilt)
      return { x: 50 + point.x * scale, y: 60 - 4.5 * (1 - open) + point.y * scale, depth: point.depth }
    })
    // The faces of its small pyramid grow out of that triangle.
    const mini = MINI.map((face, f) => {
      const points = face.map((corner) => project(corner.map((v) => v * sizes[part]) as Point, spins[part], IDLE_TILT))
      const path = faces[part][f]
      path.setAttribute(
        'd',
        outline(
          points.map((point, k) => [
            flat[k].x + (MIDDLES[part][0] + point.x - flat[k].x) * rise,
            flat[k].y + (MIDDLES[part][1] + point.y - flat[k].y) * rise,
          ]),
        ),
      )
      path.setAttribute('visibility', f > 0 && rise < 0.01 ? 'hidden' : 'visible')
      return { path, depth: mean(points.map((point) => point.depth)) }
    })
    if (rise < 0.01) faces[part][0].setAttribute('d', outline(flat.map((point) => [point.x, point.y])))
    else reorder(mini.sort((a, b) => a.depth - b.depth).map(({ path }) => path))
    return { part, group: faces[part][0].parentElement!, depth: mean(flat.map((point) => point.depth)) }
  })
  // Farthest first; once the small pyramids are up, the chosen one goes on top.
  parts.sort((a, b) => (rise < 0.01 ? a.depth - b.depth : Number(a.part === chosen) - Number(b.part === chosen)))
  reorder(parts.map(({ group }) => group))
}

export function Pyramid({ active, onPick }: { active: number | null; onPick: (part: number) => void }) {
  const svg = useRef<SVGSVGElement>(null)
  const faces = useRef<SVGPathElement[][]>([[], [], [], []])
  const pose = useRef<Pose>({
    spin: Math.PI / 6,
    tilt: IDLE_TILT,
    open: 0,
    rise: 0,
    spins: PARTS.map((part) => Math.PI / 6 + (part * Math.PI) / 2),
    sizes: PARTS.map(() => SIZE),
  })
  const moving = useRef(false)

  useLayoutEffect(() => {
    const reduced = matchMedia('(prefers-reduced-motion: reduce)')
    const current = pose.current
    const isOpen = active !== null
    const goal = isOpen ? 1 : 0
    const size = (part: number) => (part === active ? CHOSEN_SIZE : SIZE)
    let frame = 0
    let last: number | undefined
    let visible = true

    const step = (now: number) => {
      const elapsed = Math.min(now - (last ?? now), 50)
      last = now
      const ease = 1 - Math.exp(-elapsed / EASE_MS)
      // Unfold first and rise second; on the way back, sink before folding.
      const flatten = isOpen || current.rise > 0.05
      if (flatten) current.spin += (Math.round(current.spin / (2 * Math.PI)) * 2 * Math.PI - current.spin) * ease
      else current.spin += elapsed * SPIN_PER_MS
      current.tilt += ((flatten ? 0 : IDLE_TILT) - current.tilt) * ease
      current.open += ((flatten ? 1 : 0) - current.open) * ease
      current.rise += ((isOpen && current.open > 0.95 ? 1 : 0) - current.rise) * ease
      PARTS.forEach((part) => {
        current.spins[part] += elapsed * SPIN_PER_MS
        current.sizes[part] += (size(part) - current.sizes[part]) * ease
      })
      moving.current = Math.abs(goal - current.open) > 0.05 || Math.abs(goal - current.rise) > 0.05
      draw(faces.current, current, active)
      frame = requestAnimationFrame(step)
    }

    const start = () => {
      cancelAnimationFrame(frame)
      last = undefined
      if (reduced.matches) {
        Object.assign(current, {
          spin: isOpen ? 0 : Math.PI / 6,
          tilt: isOpen ? 0 : IDLE_TILT,
          open: goal,
          rise: goal,
          sizes: PARTS.map(size),
        })
        moving.current = false
        draw(faces.current, current, active)
      } else if (visible) frame = requestAnimationFrame(step)
    }

    draw(faces.current, current, active)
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
  }, [active])

  return (
    <svg ref={svg} viewBox="0 0 100 100" className="prism relative size-24 overflow-visible lg:size-36" aria-hidden>
      <g>
        {[1, 0, 2, 3].map((part) => (
          <g
            key={part}
            data-face={part}
            data-on={active === part || undefined}
            className="part cursor-pointer"
            style={{ '--dx': `${SHIFTS[part][0]}px`, '--dy': `${SHIFTS[part][1]}px` } as CSSProperties}
            // Moving the mouse, not a face sliding under it, picks a part.
            onPointerMove={(event) => event.pointerType === 'mouse' && !moving.current && onPick(part)}
            onClick={() => onPick(part)}
          >
            {PARTS.map((f) => (
              <path
                key={f}
                ref={(path) => {
                  if (path) faces.current[part][f] = path
                }}
                style={{ fill: `color-mix(in oklab, var(--series-${part + 1}) ${100 - 16 * f}%, var(--ink))` }}
                fillOpacity="0.9"
                stroke="var(--ink)"
                strokeOpacity="0.45"
                strokeLinejoin="round"
              />
            ))}
            {/* A still target while open, so a spinning face cannot change the choice. */}
            <circle className="hit" cx={MIDDLES[part][0]} cy={MIDDLES[part][1]} r="12" fill="transparent" />
          </g>
        ))}
      </g>
    </svg>
  )
}
