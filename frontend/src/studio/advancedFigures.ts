import type { Chart } from '../components/ChartPanel'
import type { TileResult } from './types'

// Plotly figures for the Week 12 charts. The backend works out every number, share and total; these only
// lay them out. The app bundles Plotly's cartesian build, which has no waterfall, funnel, treemap, indicator
// or Sankey trace, so each chart here is built from bars, lines, pies and shapes. Pure functions of a tile
// result, snapshot-tested without a browser. Colours are `var(--name)`: ChartPanel looks them up in the theme.

const colour = (name: string) => `var(--${name})`
const sum = (list: number[]) => list.reduce((a, b) => a + b, 0)
const hidden = { visible: false, fixedrange: true } as const

// Start and end are totals; each step floats from the running level to the new one.
export function waterfallFigure(t: TileResult): Chart {
  const steps = t.steps ?? []
  let level = 0
  const base: number[] = []
  const height: number[] = []
  const fill: string[] = []
  for (const s of steps) {
    if (s.kind === 'step') {
      const from = level
      level += s.value
      base.push(Math.min(from, level))
      fill.push(colour(s.value < 0 ? 'series-4' : 'series-2'))
    } else {
      level = s.value
      base.push(Math.min(0, s.value))
      fill.push(colour('series-1'))
    }
    height.push(Math.abs(s.value))
  }
  return {
    kind: 'waterfall',
    title: t.title,
    figure: {
      data: [{ type: 'bar', x: steps.map((s) => s.label), y: height, base, text: steps.map((s) => s.display), textposition: 'outside', cliponaxis: false, hovertext: steps.map((s) => `${s.label}: ${s.display}`), hoverinfo: 'text', marker: { color: fill } }],
      layout: { xaxis: { type: 'category' }, bargap: 0.25, showlegend: false },
    },
  }
}

// Each stage is a bar centred on the middle, so the bars narrow like a funnel.
export function funnelFigure(t: TileResult): Chart {
  const stages = t.stages ?? []
  const size = stages.map((s) => s.value ?? 0)
  return {
    kind: 'funnel',
    title: t.title,
    figure: {
      data: [
        {
          type: 'bar',
          orientation: 'h',
          y: stages.map((s) => s.label),
          x: size,
          base: size.map((v) => -v / 2),
          text: stages.map((s, i) => (i ? `${s.display} (${s.of_first_display} of first)` : s.display)),
          textposition: 'inside',
          insidetextanchor: 'middle',
          hovertext: stages.map((s, i) => `${s.label}: ${s.display}; ${s.of_first_display} of ${stages[0].label}${i ? `; ${s.of_previous_display} of ${stages[i - 1].label}` : ''}`),
          hoverinfo: 'text',
          marker: { color: colour('series-3') },
        },
      ],
      layout: { xaxis: { ...hidden, zeroline: false, showgrid: false }, yaxis: { type: 'category', autorange: 'reversed' }, bargap: 0.15, showlegend: false },
    },
  }
}

type Rect = { x: number; y: number; w: number; h: number }

// Squarified treemap (Bruls, Huizing and van Wijk): rows of rectangles along the shorter side, a row growing
// while that makes its worst rectangle squarer. `values` are in the order drawn, largest first.
export function squarify(values: number[], box: Rect): Rect[] {
  const out: Rect[] = values.map(() => ({ x: box.x, y: box.y, w: 0, h: 0 }))
  const kept = values.map((value, index) => ({ value, index })).filter((v) => v.value > 0)
  const total = sum(kept.map((v) => v.value))
  if (!total) return out
  const scale = (box.w * box.h) / total
  let { x, y, w, h } = box
  let i = 0
  while (i < kept.length) {
    const side = Math.min(w, h)
    const worst = (areas: number[]) => {
      const s = sum(areas)
      return Math.max((side * side * Math.max(...areas)) / (s * s), (s * s) / (side * side * Math.min(...areas)))
    }
    const row = [kept[i].value * scale]
    let j = i + 1
    while (j < kept.length && worst([...row, kept[j].value * scale]) <= worst(row)) row.push(kept[j++].value * scale)
    const s = sum(row)
    if (w >= h) {
      const width = s / h
      let top = y
      row.forEach((area, k) => {
        out[kept[i + k].index] = { x, y: top, w: width, h: area / width }
        top += area / width
      })
      x += width
      w -= width
    } else {
      const height = s / w
      let left = x
      row.forEach((area, k) => {
        out[kept[i + k].index] = { x: left, y, w: area / height, h: height }
        left += area / height
      })
      y += height
      h -= height
    }
    i = j
  }
  return out
}

// Rectangles are shapes, so hovering uses an invisible point at the middle of each.
export function treemapFigure(t: TileResult): Chart {
  const tree = [...(t.tree ?? [])].sort((a, b) => b.value - a.value)
  const rects = squarify(tree.map((p) => p.value), { x: 0, y: 0, w: 100, h: 100 })
  const top = Math.max(...tree.map((p) => p.value), 0)
  const shapes = tree.map((p, i) => ({
    type: 'rect', x0: rects[i].x, x1: rects[i].x + rects[i].w, y0: rects[i].y, y1: rects[i].y + rects[i].h,
    fillcolor: colour(p.groups ? 'line' : 'series-3'), opacity: p.groups ? 1 : 0.25 + (top ? 0.35 * (p.value / top) : 0),
    line: { color: colour('card'), width: 2 },
  }))
  const text = (p: (typeof tree)[number]) => `${p.label}: ${p.display} (${p.share_display})${p.groups ? `, ${p.groups} groups` : ''}`
  const annotations = tree.flatMap((p, i) =>
    rects[i].w > 14 && rects[i].h > 9
      ? [{ x: rects[i].x + rects[i].w / 2, y: rects[i].y + rects[i].h / 2, text: `${p.label}<br>${p.display} (${p.share_display})`, showarrow: false, font: { size: 11 } }]
      : [],
  )
  return {
    kind: 'treemap',
    title: t.title,
    figure: {
      data: [{ type: 'scatter', mode: 'markers', x: rects.map((r) => r.x + r.w / 2), y: rects.map((r) => r.y + r.h / 2), marker: { size: 28, opacity: 0 }, hovertext: tree.map(text), hoverinfo: 'text', showlegend: false }],
      layout: { xaxis: { ...hidden, range: [0, 100] }, yaxis: { ...hidden, range: [100, 0] }, shapes, annotations, showlegend: false },
    },
  }
}

// One small chart per value of the series, side by side on a grid, all on the same vertical scale.
export function smallMultiplesFigure(t: TileResult): Chart {
  const panels = t.series ?? []
  const x = t.categories ?? []
  const columns = Math.min(Math.max(panels.length, 1), 4)
  const rows = Math.ceil(panels.length / columns)
  const gapX = 0.07
  const gapY = 0.1
  const width = (1 - (columns - 1) * gapX) / columns
  const height = (1 - (rows - 1) * gapY) / rows
  const title = Math.min(0.18 * height, 0.08)
  const all = panels.flatMap((p) => p.values).filter((v): v is number => v != null)
  const range = all.length ? [Math.min(0, ...all), Math.max(0, ...all) * 1.08 || 1] : undefined
  const line = t.panel_kind === 'line'
  const layout: Record<string, unknown> = { showlegend: false, bargap: 0.25, annotations: [] as unknown[] }
  const data = panels.map((p, i) => {
    const column = i % columns
    const row = Math.floor(i / columns)
    const left = column * (width + gapX)
    const upper = 1 - row * (height + gapY)
    const n = i ? i + 1 : ''
    layout[`xaxis${n}`] = { domain: [left, left + width], anchor: `y${n}`, type: 'category', nticks: 4, tickangle: 0, tickfont: { size: 9 } }
    layout[`yaxis${n}`] = { domain: [upper - height, upper - title], anchor: `x${n}`, range, showticklabels: column === 0, tickfont: { size: 9 } }
    ;(layout.annotations as unknown[]).push({ x: left + width / 2, y: upper, xref: 'paper', yref: 'paper', xanchor: 'center', yanchor: 'top', text: p.label, showarrow: false, font: { size: 11 } })
    const common = { x, y: p.values, xaxis: `x${n}`, yaxis: `y${n}`, name: p.label, hovertext: x.map((c, j) => `${p.label}, ${c}: ${p.display[j]}`), hoverinfo: 'text' }
    return line ? { type: 'scatter', mode: 'lines', connectgaps: false, ...common } : { type: 'bar', ...common }
  })
  return { kind: 'small_multiples', title: t.title, figure: { data, layout } }
}

// A half ring: the filled part is the actual value, a thin tick marks the target. The lower half of the
// circle is a transparent slice that keeps the ring to the upper half.
export function gaugeFigure(t: TileResult): Chart {
  const [low, high] = t.axis ?? [0, 1]
  const span = high - low || 1
  const place = (v: number) => Math.min(1, Math.max(0, (v - low) / span))
  const actual = place(t.value ?? 0)
  const goal = place(t.target ?? 0)
  const tick = 0.012
  const start = Math.max(0, goal - tick / 2)
  const fill = colour('series-2')
  const track = colour('line')
  const mark = colour('ink')
  const parts =
    actual <= start
      ? [{ size: actual, fill }, { size: start - actual, fill: track }, { size: tick, fill: mark }, { size: 1 - start - tick, fill: track }]
      : [{ size: start, fill }, { size: tick, fill: mark }, { size: Math.max(0, actual - start - tick), fill }, { size: 1 - Math.max(actual, start + tick), fill: track }]
  const target = typeof t.target_display === 'string' ? t.target_display : ''
  const reach = typeof t.reach_display === 'string' ? t.reach_display : ''
  return {
    kind: 'gauge',
    title: t.title,
    figure: {
      data: [{ type: 'pie', values: [...parts.map((p) => Math.max(0, p.size)), 1], hole: 0.62, sort: false, direction: 'clockwise', rotation: -90, textinfo: 'none', hoverinfo: 'skip', marker: { colors: [...parts.map((p) => p.fill), 'rgba(0,0,0,0)'], line: { width: 0 } }, showlegend: false }],
      layout: {
        showlegend: false,
        annotations: [
          { x: 0.5, y: 0.5, xref: 'paper', yref: 'paper', xanchor: 'center', yanchor: 'bottom', text: t.display as string, showarrow: false, font: { size: Math.min(22, Math.max(12, Math.floor(180 / String(t.display ?? '').length))) } }, // a long number must fit inside the ring
          { x: 0.5, y: 0.5, xref: 'paper', yref: 'paper', xanchor: 'center', yanchor: 'top', text: `Target ${target} (${t.target_name ?? ''}), ${reach} reached`, showarrow: false, font: { size: 11 } },
        ],
      },
    },
  }
}

// One box per group from the backend's own quartiles; the whiskers run from the lowest to the highest value.
export function boxFigure(t: TileResult): Chart {
  const boxes = t.boxes ?? []
  return {
    kind: 'box_plot',
    title: t.title,
    figure: {
      data: [
        {
          type: 'box',
          x: boxes.map((b) => b.label),
          lowerfence: boxes.map((b) => b.min),
          q1: boxes.map((b) => b.q1),
          median: boxes.map((b) => b.median),
          q3: boxes.map((b) => b.q3),
          upperfence: boxes.map((b) => b.max),
          mean: boxes.map((b) => b.mean),
          boxmean: true,
          hovertext: boxes.map((b) => `${b.label} (${b.n.toLocaleString('en-US')} rows): lowest ${b.display.min}, quartiles ${b.display.q1} / ${b.display.median} / ${b.display.q3}, highest ${b.display.max}, mean ${b.display.mean}`),
          hoverinfo: 'text',
          marker: { color: colour('series-2') },
          fillcolor: colour('series-4'),
          line: { color: colour('series-2') },
        },
      ],
      layout: { xaxis: { type: 'category' }, yaxis: { title: { text: t.field ?? '' } }, showlegend: false },
    },
  }
}

// A bullet chart: a thin bar for the actual value over a wide track, and a tick at the target.
export function bulletFigure(t: TileResult): Chart {
  const rows = t.rows ?? []
  const labels = rows.map((r) => String(r[0]))
  const actual = rows.map((r) => r[1] as number | null)
  const goals = t.targets ?? []
  const shown = (t.display ?? []) as string[][]
  const goalText = Array.isArray(t.target_display) ? t.target_display : []
  const reached = Array.isArray(t.reach_display) ? t.reach_display : []
  const hover = labels.map((l, i) => `${l}: ${shown[i]?.[1]}; target ${goalText[i]}; ${reached[i]} reached`)
  const track = goals.map((g, i) => Math.max(g, actual[i] ?? 0) * 1.25)
  return {
    kind: 'bullet',
    title: t.title,
    figure: {
      data: [
        { type: 'bar', orientation: 'h', y: labels, x: track, width: 0.7, marker: { color: colour('line') }, hoverinfo: 'skip', showlegend: false },
        { type: 'bar', orientation: 'h', y: labels, x: actual, width: 0.3, text: shown.map((r) => r[1]), textposition: 'outside', cliponaxis: false, hovertext: hover, hoverinfo: 'text', marker: { color: colour('series-2') }, showlegend: false },
        { type: 'scatter', mode: 'markers', y: labels, x: goals, marker: { symbol: 'line-ns', size: 24, line: { color: colour('ink'), width: 3 } }, hovertext: hover, hoverinfo: 'text', showlegend: false },
      ],
      layout: { barmode: 'overlay', xaxis: { zeroline: false }, yaxis: { type: 'category', autorange: 'reversed' } },
    },
  }
}

// Left nodes, right nodes and a ribbon for each flow, laid out in a 100 by 100 box. A flow keeps its place
// on both sides, so the ribbons leave and arrive in the order of the nodes.
export function sankeyFigure(t: TileResult): Chart {
  const left = t.categories ?? []
  const right = t.series ?? []
  const into = right.map((r) => sum(r.values))
  const out = t.totals ?? []
  const whole = sum(out)
  const gap = 2
  const scale = whole ? (100 - gap * (Math.max(left.length, right.length) - 1)) / whole : 0
  const edge = 3
  const shapes: Record<string, unknown>[] = []
  const annotations: Record<string, unknown>[] = []
  const hoverX: number[] = []
  const hoverY: number[] = []
  const hoverText: string[] = []
  const nodes = (names: string[], totals: number[], x0: number, x1: number, anchor: 'right' | 'left') => {
    let y = 0
    return totals.map((total, i) => {
      const start = y
      y += total * scale + gap
      shapes.push({ type: 'rect', x0, x1, y0: start, y1: start + total * scale, fillcolor: colour(anchor === 'right' ? 'series-1' : 'series-2'), line: { width: 0 } })
      annotations.push({ x: anchor === 'right' ? x0 - 1 : x1 + 1, y: start + (total * scale) / 2, text: names[i], showarrow: false, xanchor: anchor, font: { size: 11 } })
      return start
    })
  }
  const from = nodes(left, out, 0, edge, 'right')
  const to = nodes(right.map((r) => r.label), into, 100 - edge, 100, 'left')
  const sent = left.map(() => 0)
  const taken = right.map(() => 0)
  right.forEach((r, j) =>
    left.forEach((name, i) => {
      const flow = r.values[i]
      if (!flow) return
      const a = from[i] + sent[i]
      const b = to[j] + taken[j]
      sent[i] += flow * scale
      taken[j] += flow * scale
      const size = flow * scale
      const [x0, x1, mid] = [edge, 100 - edge, 50]
      shapes.push({
        type: 'path',
        path: `M ${x0},${a} C ${mid},${a} ${mid},${b} ${x1},${b} L ${x1},${b + size} C ${mid},${b + size} ${mid},${a + size} ${x0},${a + size} Z`,
        fillcolor: colour('series-3'), opacity: 0.45, line: { width: 0 },
      })
      hoverX.push(mid)
      hoverY.push((a + b) / 2 + size / 2)
      hoverText.push(`${name} to ${r.label}: ${r.display[i]}`)
    }),
  )
  return {
    kind: 'sankey',
    title: t.title,
    figure: {
      data: [{ type: 'scatter', mode: 'markers', x: hoverX, y: hoverY, marker: { size: 18, opacity: 0 }, hovertext: hoverText, hoverinfo: 'text', showlegend: false }],
      layout: { xaxis: { ...hidden, range: [-24, 124] }, yaxis: { ...hidden, range: [102, -2] }, shapes, annotations, showlegend: false },
    },
  }
}
