import type { Chart } from '../components/ChartPanel'
import type { TileResult } from './types'

// Plotly figures for the bar and line tiles. Pure functions of a tile result, so they can be
// snapshot-tested without a browser; ChartPanel's `styled` applies the theme when they are drawn.

const labels = (t: TileResult) => (t.rows ?? []).map((r) => String(r[0]))
const values = (t: TileResult) => (t.rows ?? []).map((r) => (r[1] as number | null))
const dim = (t: TileResult) => (t.highlight?.length ? (label: string) => (t.highlight!.includes(label) ? 1 : 0.35) : () => 1)

export function barFigure(t: TileResult): Chart {
  const x = labels(t)
  const faded = dim(t)
  return {
    kind: 'bar',
    title: t.title,
    figure: {
      data: [
        {
          type: 'bar',
          x,
          y: values(t),
          text: t.display as string[],
          textposition: 'auto',
          hovertext: (t.reasons ?? []).map((why, i) => why ?? (t.display as string[])[i]),
          hoverinfo: 'text+x',
          marker: { opacity: x.map(faded) },
        },
      ],
      layout: { xaxis: { type: 'category' }, bargap: 0.25 },
    },
  }
}

export function lineFigure(t: TileResult): Chart {
  const x = labels(t)
  const faded = dim(t)
  return {
    kind: 'line',
    title: t.title,
    figure: {
      data: [
        {
          type: 'scatter',
          mode: 'lines+markers',
          x,
          y: values(t),
          text: t.display as string[],
          hovertext: (t.reasons ?? []).map((why, i) => why ?? (t.display as string[])[i]),
          hoverinfo: 'text+x',
          connectgaps: false,
          marker: { size: x.map((l) => (faded(l) === 1 ? 8 : 5)), opacity: x.map(faded) },
        },
      ],
      layout: { xaxis: { type: 'category' } },
    },
  }
}
