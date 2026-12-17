import Plotly from 'plotly.js-cartesian-dist-min'
import { useEffect, useState } from 'react'
import createPlotlyComponent from 'react-plotly.js/factory'

export type Chart = { kind: string; title: string; figure: { data: Record<string, unknown>[]; layout: Record<string, unknown> } }

const Plot = createPlotlyComponent(Plotly)
// Plotly's own "send to cloud" button would upload the chart's data, so it is switched off.
const CONFIG = { showSendToCloud: false, displaylogo: false, responsive: true }

// Plotly cannot read CSS variables, so the theme's colours are looked up and redone when it changes.
function useTheme() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme)
  useEffect(() => {
    const watch = new MutationObserver(() => setTheme(document.documentElement.dataset.theme))
    watch.observe(document.documentElement, { attributeFilter: ['data-theme'] })
    return () => watch.disconnect()
  }, [])
  return theme
}

// A figure can name a theme colour as `var(--name)`; Plotly cannot read those, so they are replaced here.
function themed<T>(value: T, colour: (name: string) => string): T {
  if (typeof value === 'string') {
    const named = /^var\(--([\w-]+)\)$/.exec(value)
    return (named ? colour(named[1]) : value) as T
  }
  if (Array.isArray(value)) return value.map((item) => themed(item, colour)) as T
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, themed(item, colour)])) as T
  return value
}

function styled({ kind, figure }: Chart) {
  const css = getComputedStyle(document.documentElement)
  const colour = (name: string) => css.getPropertyValue(`--${name}`).trim()
  const axis = { gridcolor: colour('line'), griddash: 'dash', zerolinecolor: colour('line'), linecolor: colour('line'), automargin: true }
  const data = themed(structuredClone(figure.data), colour)
  if (kind === 'heatmap' || kind === 'contingency' || kind === 'confusion') Object.assign(data[0], { colorscale: [[0, colour('muted')], [0.5, colour('card')], [1, colour('accent')]] })
  if (kind === 'forecast') Object.assign(data[0], { fillcolor: colour('line'), hoverinfo: 'skip' })
  // The palette is one hue, so clusters differ by shape and by alternating light and dark.
  if (kind === 'clusters') {
    const shades = ['series-1', 'series-4', 'series-2', 'series-3'].map(colour)
    const shapes = ['circle', 'diamond', 'square', 'cross', 'triangle-up', 'x', 'star', 'hexagon']
    data.forEach((trace, i) => {
      trace.marker = { size: 6, opacity: 0.8, symbol: shapes[i % shapes.length], color: shades[i % shades.length] }
    })
  }
  // Several lines: one hue, so they differ by shade and by dash as well.
  if (kind === 'line' && data.length > 1) {
    const shades = ['series-1', 'series-4', 'series-2', 'series-3'].map(colour)
    const dashes = ['solid', 'dash', 'dot', 'dashdot']
    data.forEach((trace, i) => {
      trace.line = { color: shades[i % shades.length], dash: dashes[Math.floor(i / shades.length) % dashes.length], width: 2 }
    })
  }
  // A gap-coloured outline keeps neighbouring bars apart.
  for (const trace of data) if (trace.type === 'bar') trace.marker = { ...(trace.marker as object), line: { color: colour('card'), width: 2 } }
  const own = themed(structuredClone(figure.layout), colour) as { xaxis?: object; yaxis?: object; [axis: string]: unknown }
  // Small multiples have an axis pair per panel; they are styled like the first.
  const more = Object.fromEntries(Object.keys(own).filter((key) => /^[xy]axis\d+$/.test(key)).map((key) => [key, { ...axis, ...(own[key] as object) }]))
  const layout = {
    ...own,
    ...more,
    title: undefined, // shown as the card's heading
    xaxis: { ...axis, ...own.xaxis },
    yaxis: { ...axis, ...own.yaxis },
    paper_bgcolor: 'rgba(0,0,0,0)',
    plot_bgcolor: 'rgba(0,0,0,0)',
    font: { family: "'Inter Tight Variable', system-ui, sans-serif", color: colour('ink'), size: 12 },
    colorway: [colour('series-2'), colour('series-1'), colour('series-3'), colour('series-4')],
    margin: { l: 56, r: 16, t: 16, b: 48 },
    hoverlabel: { bgcolor: colour('card'), bordercolor: colour('line'), font: { color: colour('ink') } },
    legend: { orientation: 'h', y: -0.25 },
    autosize: true,
  }
  return { data, layout }
}

export default function ChartPanel({ charts }: { charts: Chart[] }) {
  useTheme()
  return (
    <div className="mt-3 grid gap-3">
      {charts.map((chart, i) => {
        const { data, layout } = styled(chart)
        return (
          <figure key={`${i}-${chart.title}`} className="card min-w-0 p-5">
            <figcaption className="text-lg font-semibold break-words">{chart.title}</figcaption>
            <div role="img" aria-label={chart.title} className="mt-2 h-80 min-w-0">
              <Plot data={data} layout={layout} config={CONFIG} useResizeHandler style={{ width: '100%', height: '100%' }} />
            </div>
          </figure>
        )
      })}
    </div>
  )
}

// One figure with no card around it, for a Studio tile. Clicking a point reports its label, and whether
// Ctrl or Cmd was held (add to the selection rather than replace it).
export function PlotFigure({ chart, onPick, onHover }: { chart: Chart; onPick?: (label: string, additive: boolean) => void; onHover?: (label: string | null, at?: { x: number; y: number }) => void }) {
  useTheme()
  const { data, layout } = styled(chart)
  const pick = onPick && ((event: { points: { x?: unknown; label?: unknown }[]; event?: MouseEvent }) => {
    const x = event.points[0]?.x ?? event.points[0]?.label // a slice of a pie has a label, not an x
    if (x !== undefined) onPick(String(x), Boolean(event.event?.ctrlKey || event.event?.metaKey))
  })
  // A tooltip page (Week 13) follows the pointer: the label under it, and where the pointer is.
  const hover = onHover && ((event: { points: { x?: unknown; label?: unknown }[]; event?: MouseEvent }) => {
    const x = event.points[0]?.x ?? event.points[0]?.label
    if (x !== undefined) onHover(String(x), { x: event.event?.clientX ?? 0, y: event.event?.clientY ?? 0 })
  })
  return <Plot data={data} layout={layout} config={CONFIG} onClick={pick} onHover={hover} onUnhover={onHover && (() => onHover(null))} useResizeHandler style={{ width: '100%', height: '100%' }} />
}
