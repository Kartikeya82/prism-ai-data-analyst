import type { Chart } from '../components/ChartPanel'
import { bulletFigure, boxFigure, funnelFigure, gaugeFigure, sankeyFigure, smallMultiplesFigure, treemapFigure, waterfallFigure } from './advancedFigures'
import { barFigure, lineFigure } from './figures'
import type { TileResult } from './types'

// Plotly figures for the Week 11 charts. The backend works out every number, share and bin; these only lay
// them out. Pure functions of a tile result, so they are snapshot-tested without a browser.

const labels = (t: TileResult) => (t.rows ?? []).map((r) => String(r[0]))
const values = (t: TileResult) => (t.rows ?? []).map((r) => r[1] as number | null)
const dim = (t: TileResult) => (t.highlight?.length ? (label: string) => (t.highlight!.includes(label) ? 1 : 0.35) : () => 1)

export function stackedFigure(t: TileResult): Chart {
  const percent = t.kind === 'stacked_bar_100'
  const x = t.categories ?? []
  const faded = dim(t)
  const data = (t.series ?? []).map((s, i) => ({
    type: 'bar',
    name: s.label,
    x,
    y: percent ? s.shares : s.values,
    text: s.display,
    hovertext: x.map((c, j) => `${c}, ${s.label}: ${s.display[j]}${percent && s.shares?.[j] != null ? ` (${(s.shares[j] * 100).toFixed(1)}%)` : ''}`),
    hoverinfo: 'text',
    marker: { opacity: x.map(faded), pattern: { shape: i >= 4 ? '/' : '' } }, // the palette has four shades: later stacks are hatched
  }))
  return {
    kind: 'stacked',
    title: t.title,
    figure: { data, layout: { barmode: 'stack', bargap: 0.25, xaxis: { type: 'category' }, yaxis: percent ? { tickformat: '.0%', range: [0, 1] } : {}, showlegend: true } },
  }
}

export function areaFigure(t: TileResult): Chart {
  return {
    kind: 'area',
    title: t.title,
    figure: {
      data: [{ type: 'scatter', mode: 'lines', fill: 'tozeroy', x: labels(t), y: values(t), text: t.display as string[], hovertext: (t.reasons ?? []).map((why, i) => why ?? (t.display as string[])[i]), hoverinfo: 'text+x', connectgaps: false }],
      layout: { xaxis: { type: 'category' } },
    },
  }
}

export function stackedAreaFigure(t: TileResult): Chart {
  const x = t.categories ?? []
  const data = (t.series ?? []).map((s) => ({
    type: 'scatter',
    mode: 'lines',
    stackgroup: 'one',
    name: s.label,
    x,
    y: s.values,
    text: s.display,
    hovertext: x.map((c, j) => `${c}, ${s.label}: ${s.display[j]}`),
    hoverinfo: 'text',
  }))
  return { kind: 'stacked', title: t.title, figure: { data, layout: { xaxis: { type: 'category' }, showlegend: true } } }
}

export function comboFigure(t: TileResult): Chart {
  const x = labels(t)
  const rows = t.rows ?? []
  const shown = (t.display ?? []) as string[][]
  const names = t.names ?? ['', '']
  const faded = dim(t)
  const bars = { type: 'bar', name: names[0], x, y: rows.map((r) => r[1] as number | null), text: shown.map((r) => r[1]), hovertext: shown.map((r) => `${names[0]}: ${r[1]}`), hoverinfo: 'text+x', marker: { opacity: x.map(faded) } }
  const line = { type: 'scatter', mode: 'lines+markers', name: names[1], yaxis: 'y2', x, y: rows.map((r) => r[2] as number | null), text: shown.map((r) => r[2]), hovertext: shown.map((r) => `${names[1]}: ${r[2]}`), hoverinfo: 'text+x', connectgaps: false }
  return {
    kind: 'combo',
    title: t.title,
    figure: {
      data: [bars, line],
      layout: { xaxis: { type: 'category' }, yaxis: { title: { text: names[0] } }, yaxis2: { title: { text: names[1] }, overlaying: 'y', side: 'right', showgrid: false }, bargap: 0.25, showlegend: true },
    },
  }
}

export function pieFigure(t: TileResult): Chart {
  const x = labels(t)
  const faded = dim(t)
  return {
    kind: 'pie',
    title: t.title,
    figure: {
      data: [{ type: 'pie', labels: x, values: values(t), hole: t.kind === 'donut' ? 0.55 : 0, sort: false, direction: 'clockwise', text: t.share_display, textinfo: 'label+text', hovertext: x.map((l, i) => `${l}: ${(t.display as string[])[i]} (${t.share_display?.[i]})`), hoverinfo: 'text', pull: x.map((l) => (t.highlight?.length && faded(l) === 1 ? 0.08 : 0)) }],
      layout: { showlegend: true },
    },
  }
}

export function histogramFigure(t: TileResult): Chart {
  const bins = t.bins ?? []
  return {
    kind: 'histogram',
    title: t.title,
    figure: {
      data: [{ type: 'bar', x: bins.map((b) => (b.low + b.high) / 2), y: bins.map((b) => b.count), width: bins.map((b) => b.high - b.low), text: bins.map((b) => b.count.toLocaleString('en-US')), textposition: 'auto', hovertext: bins.map((b) => `${b.label}: ${b.count.toLocaleString('en-US')} (includes ${b.low}, leaves out ${b.high})`), hoverinfo: 'text' }],
      layout: { xaxis: { title: { text: t.axis_title ?? '' } }, yaxis: { title: { text: 'rows' } }, bargap: 0.04 },
    },
  }
}

export function heatmapFigure(t: TileResult): Chart {
  return {
    kind: 'heatmap',
    title: t.title,
    figure: {
      data: [{ type: 'heatmap', x: t.column_labels, y: t.row_labels, z: t.cells, text: t.display, texttemplate: '%{text}', hovertemplate: '%{y}, %{x}: %{text}<extra></extra>', hoverongaps: false }],
      layout: { xaxis: { type: 'category' }, yaxis: { type: 'category', autorange: 'reversed' } },
    },
  }
}

export function scatterFigure(t: TileResult): Chart {
  const points = t.points ?? []
  return {
    kind: 'scatter-points',
    title: t.title,
    figure: {
      data: [{ type: 'scatter', mode: 'markers', x: points.map((p) => p[1]), y: points.map((p) => p[2]), hovertext: points.map((p, i) => `${p[0]}: ${t.x_display?.[i]}, ${t.y_display?.[i]}`), hoverinfo: 'text', marker: { size: 7, opacity: 0.7 } }],
      layout: { xaxis: { title: { text: t.x_title ?? '' } }, yaxis: { title: { text: t.y_title ?? '' } } },
    },
  }
}

// The Plotly figure of a finished tile, or null when it has none: a kind not drawn with Plotly, or a chart that
// shows n/a (a pie of too many slices) and has no numbers to draw. The tile says why instead.
export function figureFor(t: TileResult): Chart | null {
  switch (t.kind) {
    case 'bar': return t.rows ? barFigure(t) : null
    case 'line': return t.rows ? lineFigure(t) : null
    case 'area': return t.rows ? areaFigure(t) : null
    case 'combo': return t.rows ? comboFigure(t) : null
    case 'pie':
    case 'donut': return t.rows ? pieFigure(t) : null
    case 'stacked_bar':
    case 'stacked_bar_100': return t.categories ? stackedFigure(t) : null
    case 'stacked_area': return t.categories ? stackedAreaFigure(t) : null
    case 'histogram': return t.bins ? histogramFigure(t) : null
    case 'heatmap': return t.cells ? heatmapFigure(t) : null
    case 'scatter': return t.points ? scatterFigure(t) : null
    case 'waterfall': return t.steps ? waterfallFigure(t) : null
    case 'funnel': return t.stages ? funnelFigure(t) : null
    case 'treemap': return t.tree ? treemapFigure(t) : null
    case 'small_multiples': return t.series ? smallMultiplesFigure(t) : null
    case 'gauge': return t.axis ? gaugeFigure(t) : null
    case 'box_plot': return t.boxes ? boxFigure(t) : null
    case 'bullet': return t.targets ? bulletFigure(t) : null
    case 'sankey': return t.series ? sankeyFigure(t) : null
    default: return null
  }
}
