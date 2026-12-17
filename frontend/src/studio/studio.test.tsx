import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { Reply } from './AskPanel'
import { EngineNotice } from './Notices'
import { PowerBiPart, Summary } from './ExportDialog'
import { openStudio } from './openStudio'
import Canvas, { placements } from './Canvas'
import { squarify } from './advancedFigures'
import { areaFigure, comboFigure, figureFor, heatmapFigure, histogramFigure, pieFigure, scatterFigure, stackedAreaFigure, stackedFigure } from './chartFigures'
import { cellStyle } from './cellStyle'
import { barFigure, lineFigure } from './figures'
import ChartTile from './tiles/ChartTile'
import MatrixTile from './tiles/MatrixTile'
import KpiTile from './tiles/KpiTile'
import TableTile from './tiles/TableTile'
import type { Spec, TileResult } from './types'

// Plotly needs a browser; the figures are snapshotted instead of the chart it draws.
vi.mock('../components/ChartPanel', () => ({ PlotFigure: () => null }))

// Render snapshots, one per tile type. The bar and line tiles hand a Plotly figure to the chart
// library, which needs a browser, so their figures are what is snapshotted.

const done: Pick<TileResult, 'status' | 'level' | 'checks'> = { status: 'done', level: 'Query checked', checks: [] }

const kpi: TileResult = { ...done, tile_id: 'k', kind: 'kpi', title: 'Revenue', value: 1234.5, display: '$1,234.50' }
const kpiNa: TileResult = { ...done, tile_id: 'k', kind: 'kpi', title: 'Growth', value: null, display: 'n/a', note: 'Growth compares two periods of equal length: pick a date range.' }
const bar: TileResult = {
  ...done, tile_id: 'b', kind: 'bar', title: 'Revenue by region', highlight: ['North'],
  rows: [['North', 120], ['South', 80], ['Unknown', null]], display: ['120', '80', 'n/a'], reasons: [null, null, 'The denominator is zero or missing.'],
}
const line: TileResult = {
  ...done, tile_id: 'l', kind: 'line', title: 'Orders by month', highlight: [],
  rows: [['2026-01', 10], ['2026-02', 14]], display: ['10', '14'], reasons: [null, null],
}
const table: TileResult = {
  ...done, tile_id: 't', kind: 'table', title: 'By product',
  columns: [{ id: 'label', title: 'product' }, { id: 'total', title: 'total' }],
  rows: [['P1', 5]], display: [['P1', '5']], notes: ['Showing the first 500 of 5,187 rows, in the order of the dimension\'s sort rule.'],
}

describe('tile renders', () => {
  it('kpi', () => expect(renderToStaticMarkup(<KpiTile title="Revenue" result={kpi} />)).toMatchSnapshot())
  it('kpi that is n/a says why', () => expect(renderToStaticMarkup(<KpiTile title="Growth" result={kpiNa} />)).toMatchSnapshot())
  it('table with its note', () => expect(renderToStaticMarkup(<TableTile title="By product" result={table} />)).toMatchSnapshot())
  it('loading, failed and updating', () => {
    expect(renderToStaticMarkup(<KpiTile title="Revenue" />)).toMatchSnapshot('loading')
    expect(renderToStaticMarkup(<KpiTile title="Revenue" result={{ ...kpi, status: 'failed', error: 'The engine stopped.' }} />)).toMatchSnapshot('failed')
    expect(renderToStaticMarkup(<KpiTile title="Revenue" result={kpi} updating />)).toMatchSnapshot('updating')
  })
  it('bar figure', () => expect(barFigure(bar)).toMatchSnapshot())
  it('line figure', () => expect(lineFigure(line)).toMatchSnapshot())
})

describe('calculation tiles (Week 10) use the same tiles', () => {
  const share: TileResult = {
    ...done, tile_id: 's', kind: 'bar', title: 'Share of amount',
    rows: [['North', 0.6], ['South', 0.4], ['Unknown', null]], display: ['60.0%', '40.0%', 'n/a'],
    reasons: [null, null, 'There is no value for this group.'],
  }
  const yoy: TileResult = {
    ...done, tile_id: 'y', kind: 'line', title: 'amount vs last year',
    rows: [['2025-01', null], ['2026-01', 0.25]], display: ['n/a', '25.0%'],
    reasons: ['There is no data for the same month last year.', null],
  }
  const ranks: TileResult = {
    ...done, tile_id: 'r', kind: 'table', title: 'Rank by amount',
    columns: [{ id: 'label', title: 'product' }, { id: 'total', title: 'total' }, { id: 'rank', title: 'rank' }],
    rows: [['P1', 10, 1], ['P2', 10, 1], ['P3', 4, 3]], display: [['P1', '10', '1'], ['P2', '10', '1'], ['P3', '4', '3']],
  }
  it('shows shares as percents and says why a group has none', () => {
    const data = barFigure(share).figure.data[0] as { text: string[]; hovertext: string[] }
    expect(data.text).toEqual(['60.0%', '40.0%', 'n/a'])
    expect(data.hovertext[2]).toContain('no value')
  })
  it('a comparison that cannot be made is n/a with its reason on hover', () => {
    const data = lineFigure(yoy).figure.data[0] as { text: string[]; hovertext: string[] }
    expect(data.text).toEqual(['n/a', '25.0%'])
    expect(data.hovertext[0]).toBe('There is no data for the same month last year.')
  })
  it('ranks are whole numbers in a table', () => {
    const html = renderToStaticMarkup(<TableTile title="Rank by amount" result={ranks} />)
    expect(html).toContain('>3<')
    expect(html).not.toContain('3.0')
  })
})

describe('the Week 11 charts', () => {
  const stack: TileResult = {
    ...done, tile_id: 's', kind: 'stacked_bar', title: 'Revenue by region and status', highlight: ['North'],
    categories: ['North', 'South'], totals: [150, 80], rows: [['North', 150], ['South', 80]], display: ['150', '80'],
    series: [
      { label: 'cancelled', values: [30, 0], display: ['30', '0'], shares: [0.2, 0] },
      { label: 'completed', values: [120, 80], display: ['120', '80'], shares: [0.8, 1] },
    ],
  }
  const trend: TileResult = { ...done, tile_id: 'a', kind: 'area', title: 'Revenue by month', highlight: [], rows: [['2026-01', 10], ['2026-02', null]], display: ['10', 'n/a'], reasons: [null, 'There are no values to work out this measure.'] }
  const combo: TileResult = {
    ...done, tile_id: 'c', kind: 'combo', title: 'Revenue and orders by region', highlight: [],
    rows: [['North', 120, 4], ['South', 80, 3]], display: [['North', '$120', '4'], ['South', '$80', '3']],
    parts: [{ measure: 'total', type: 'bar', axis: 'left' }, { measure: 'rows', type: 'line', axis: 'right' }], names: ['Sum of amount', 'Number of rows'],
  }
  const pie: TileResult = { ...done, tile_id: 'p', kind: 'pie', title: 'Rows by status', highlight: ['completed'], rows: [['cancelled', 30], ['completed', 70]], display: ['30', '70'], reasons: [null, null], shares: [0.3, 0.7], share_display: ['30.0%', '70.0%'] }
  const histogram: TileResult = {
    ...done, tile_id: 'h', kind: 'histogram', title: 'Distribution of amount', axis_title: 'amount (bin width 50)', count: 5, notes: ['5 values in 2 bins of width 50. Each bin includes its lower edge and leaves out its upper one.'],
    bins: [{ low: 0, high: 50, count: 3, label: '0 to 50' }, { low: 50, high: 100, count: 2, label: '50 to 100' }],
  } as TileResult
  const heat: TileResult = {
    ...done, tile_id: 'm', kind: 'heatmap', title: 'Average by region and status', measure: 'average', row_labels: ['North', 'South'], column_labels: ['cancelled', 'completed'],
    cells: [[10, 20], [null, 30]], display: [['10', '20'], ['n/a', '30']], notes: ['An n/a cell is a pair of groups with no rows, or with no values to work the measure out from.'],
  } as TileResult
  const matrix: TileResult = { ...heat, kind: 'matrix', title: 'Average amount', styles: [[{ background: '#c8e6c9' }, { bar: 0.5, bar_color: '#bbdefb' }], [null, { background: '#ffcdd2' }]] }
  const scatter: TileResult = {
    ...done, tile_id: 'x', kind: 'scatter', title: 'Total against units by product', points: [['P1', 10, 2], ['P2', 30, 5]],
    x_display: ['10', '30'], y_display: ['2', '5'], x_title: 'total', y_title: 'units', sampled: true, notes: ['The data has more than 1,000 groups, so this shows a sample of 1,000 points. The sample is the same every time.'],
  }
  const tooMany: TileResult = { ...done, tile_id: 'p', kind: 'pie', title: 'Rows by product', value: null, display: 'n/a', note: 'This would be a pie of 40 slices; a pie or donut shows at most 8.' }

  it('stacked bar', () => expect(stackedFigure(stack)).toMatchSnapshot())
  it('100% stacked bar shows each part as a share and runs to 100%', () => {
    const chart = stackedFigure({ ...stack, kind: 'stacked_bar_100' })
    expect(chart).toMatchSnapshot()
    expect((chart.figure.layout.yaxis as { range: number[] }).range).toEqual([0, 1])
  })
  it('area', () => expect(areaFigure(trend)).toMatchSnapshot())
  it('stacked area', () => expect(stackedAreaFigure({ ...stack, kind: 'stacked_area' })).toMatchSnapshot())
  it('combo has bars on the left axis and a line on the right', () => expect(comboFigure(combo)).toMatchSnapshot())
  it('pie and donut', () => {
    expect(pieFigure(pie)).toMatchSnapshot('pie')
    expect(pieFigure({ ...pie, kind: 'donut' })).toMatchSnapshot('donut')
  })
  it('histogram shows the bin width on the axis', () => expect(histogramFigure(histogram)).toMatchSnapshot())
  it('heatmap', () => expect(heatmapFigure(heat)).toMatchSnapshot())
  it('scatter', () => expect(scatterFigure(scatter)).toMatchSnapshot())
  it('matrix with conditional formatting', () => expect(renderToStaticMarkup(<MatrixTile title="Average amount" result={matrix} />)).toMatchSnapshot())
  it('table cells take their rules\' styles', () => {
    const styled: TileResult = { ...table, styles: [[null, { background: '#c8e6c9' }]] }
    expect(renderToStaticMarkup(<TableTile title="By product" result={styled} />)).toMatchSnapshot()
  })
  it('a data bar is a part of the cell\'s width', () => {
    expect(cellStyle({ bar: 0.25, bar_color: '#bbdefb' })?.backgroundImage).toBe('linear-gradient(90deg, #bbdefb 25.0%, transparent 25.0%)')
    expect(cellStyle(null)).toBeUndefined()
  })
  it('a chart that is n/a has no figure and says why', () => {
    expect(figureFor(tooMany)).toBeNull()
    const html = renderToStaticMarkup(<ChartTile title="Rows by product" result={tooMany} />)
    expect(html).toContain('a pie or donut shows at most 8')
  })
  it('every drawn kind has a figure', () => {
    for (const t of [stack, { ...stack, kind: 'stacked_bar_100' as const }, { ...stack, kind: 'stacked_area' as const }, trend, combo, pie, { ...pie, kind: 'donut' as const }, histogram, heat, scatter]) expect(figureFor(t), t.kind).not.toBeNull()
  })
  it('notes under a chart are shown with it', () => {
    expect(renderToStaticMarkup(<ChartTile title="x" result={scatter} />)).toContain('a sample of 1,000 points')
  })
})

describe('the Week 12 charts', () => {
  const waterfall: TileResult = {
    ...done, tile_id: 'w', kind: 'waterfall', title: 'Revenue change by status, 2025 to 2026',
    steps: [
      { label: '2025', value: 100, display: '100', kind: 'start' },
      { label: 'cancelled', value: -30, display: '-30', kind: 'step' },
      { label: 'completed', value: 50, display: '+50', kind: 'step' },
      { label: '2026', value: 120, display: '120', kind: 'end' },
    ],
  }
  const funnel: TileResult = {
    ...done, tile_id: 'f', kind: 'funnel', title: 'Orders by status',
    stages: [
      { label: 'placed', value: 100, display: '100', of_first: 1, of_first_display: '100.0%', of_previous: null, of_previous_display: '' },
      { label: 'paid', value: 60, display: '60', of_first: 0.6, of_first_display: '60.0%', of_previous: 0.6, of_previous_display: '60.0%' },
    ],
  }
  const tree: TileResult = {
    ...done, tile_id: 't', kind: 'treemap', title: 'Revenue by product', notes: ['The 2 smallest groups are grouped as \'Other\'; its value is the sum of theirs.'],
    tree: [
      { label: 'P1', value: 50, display: '50', share: 0.5, share_display: '50.0%' },
      { label: 'P2', value: 30, display: '30', share: 0.3, share_display: '30.0%' },
      { label: 'Other', value: 20, display: '20', share: 0.2, share_display: '20.0%', groups: 2 },
    ],
  }
  const multiples: TileResult = {
    ...done, tile_id: 'm', kind: 'small_multiples', title: 'Revenue by month, one chart per status', panel_kind: 'line',
    categories: ['2026-01', '2026-02'],
    series: [
      { label: 'cancelled', values: [3, 5], display: ['3', '5'] },
      { label: 'completed', values: [10, 14], display: ['10', '14'] },
      { label: 'pending', values: [0, 2], display: ['0', '2'] },
    ],
  }
  const gauge: TileResult = {
    ...done, tile_id: 'g', kind: 'gauge', title: 'Revenue against target', value: 60, display: '60', target: 100, target_display: '100', target_name: 'fixed target', reach: 0.6, reach_display: '60.0%', axis: [0, 125],
  }
  const box: TileResult = {
    ...done, tile_id: 'x', kind: 'box_plot', title: 'amount by status', field: 'amount',
    boxes: [{ label: 'completed', n: 8, min: 1, q1: 2, median: 3, q3: 4, max: 9, mean: 3.5, display: { min: '1', q1: '2', median: '3', q3: '4', max: '9', mean: '3.5' } }],
  }
  const bullet: TileResult = {
    ...done, tile_id: 'u', kind: 'bullet', title: 'Revenue against target by region', rows: [['North', 60], ['South', 120]], display: [['North', '60'], ['South', '120']],
    targets: [100, 100], target_display: ['100', '100'], reach: [0.6, 1.2], reach_display: ['60.0%', '120.0%'], actual_name: 'total', target_name: 'fixed target',
  }
  const sankey: TileResult = {
    ...done, tile_id: 's', kind: 'sankey', title: 'Revenue from region to status', measure: 'total',
    categories: ['North', 'South'], totals: [40, 60], rows: [['North', 40], ['South', 60]], display: ['40', '60'],
    series: [
      { label: 'cancelled', values: [10, 0], display: ['10', '0'] },
      { label: 'completed', values: [30, 60], display: ['30', '60'] },
    ],
  }
  const all = [waterfall, funnel, tree, multiples, gauge, box, bullet, sankey]

  it('every one has a figure', () => {
    for (const t of all) expect(figureFor(t), t.kind).not.toBeNull()
  })
  it('one with n/a and no numbers has none, and says why', () => {
    const na: TileResult = { ...done, tile_id: 'n', kind: 'treemap', title: 'Revenue by product', value: null, display: 'n/a', note: 'This would have 5,187 groups.' }
    expect(figureFor(na)).toBeNull()
    expect(renderToStaticMarkup(<ChartTile title="Revenue by product" result={na} />)).toContain('5,187 groups')
  })
  it('waterfall', () => expect(figureFor(waterfall)).toMatchSnapshot())
  it('waterfall steps float from the running level to the next and end on the end total', () => {
    const bars = figureFor(waterfall)!.figure.data[0] as { base: number[]; y: number[] }
    expect(bars.base).toEqual([0, 70, 70, 0]) // 100, down to 70, back up to 120, the end total
    expect(bars.y).toEqual([100, 30, 50, 120])
    expect(bars.base[2] + bars.y[2]).toBe(120)
  })
  it('funnel', () => expect(figureFor(funnel)).toMatchSnapshot())
  it('treemap', () => expect(figureFor(tree)).toMatchSnapshot())
  it('treemap rectangles fill the box in proportion to their values', () => {
    const rects = squarify([50, 30, 20], { x: 0, y: 0, w: 100, h: 100 })
    expect(rects.map((r) => Math.round(r.w * r.h))).toEqual([5000, 3000, 2000])
    for (const r of rects) expect(r.x >= 0 && r.y >= 0 && r.x + r.w <= 100.0001 && r.y + r.h <= 100.0001).toBe(true)
    expect(squarify([5, 0], { x: 0, y: 0, w: 10, h: 10 })[1].w).toBe(0) // a part of zero has no area
  })
  it('small multiples', () => expect(figureFor(multiples)).toMatchSnapshot())
  it('small multiples share one vertical scale and have one panel each', () => {
    const { data, layout } = figureFor(multiples)!.figure
    expect(data).toHaveLength(3)
    const ranges = ['yaxis', 'yaxis2', 'yaxis3'].map((k) => (layout[k] as { range: number[] }).range)
    expect(new Set(ranges.map((r) => r.join())).size).toBe(1)
    expect(ranges[0][1]).toBeGreaterThanOrEqual(14)
  })
  it('gauge', () => expect(figureFor(gauge)).toMatchSnapshot())
  it('gauge ring slices add up to the half ring', () => {
    const ring = figureFor(gauge)!.figure.data[0] as { values: number[] }
    expect(ring.values.slice(0, -1).reduce((a, b) => a + b, 0)).toBeCloseTo(1)
    expect(ring.values.at(-1)).toBe(1) // the transparent lower half
    const over = figureFor({ ...gauge, value: 110, axis: [0, 137.5] })!.figure.data[0] as { values: number[] }
    expect(over.values.slice(0, -1).reduce((a, b) => a + b, 0)).toBeCloseTo(1)
  })
  it('box plot', () => expect(figureFor(box)).toMatchSnapshot())
  it('bullet', () => expect(figureFor(bullet)).toMatchSnapshot())
  it('sankey', () => expect(figureFor(sankey)).toMatchSnapshot())
  it('sankey ribbons are as thick as their flows and leave no gaps in a node', () => {
    const { layout } = figureFor(sankey)!.figure
    const shapes = layout.shapes as { type: string; path?: string }[]
    expect(shapes.filter((s) => s.type === 'rect')).toHaveLength(4)
    expect(shapes.filter((s) => s.type === 'path')).toHaveLength(3) // the flow of 0 has no ribbon
  })
  it('notes under a chart are shown with it', () => {
    expect(renderToStaticMarkup(<ChartTile title="Revenue by product" result={tree} />)).toContain('grouped as')
  })
})

describe('canvas', () => {
  const spec: Spec = {
    filters: [], dimensions: [],
    tiles: [{ id: 'k', kind: 'kpi' }, { id: 'b', kind: 'bar' }, { id: 'x', kind: 'kpi' }],
    layout: [{ tile: 'k', x: 0, y: 0, w: 3, h: 2 }, { tile: 'b', x: 3, y: 0, w: 6, h: 4 }],
  }
  it('puts a tile the layout forgot underneath the others', () => {
    expect(placements(spec).x).toEqual({ tile: 'x', x: 0, y: 4, w: 6, h: 3 })
  })
  it('shows a loading frame for every tile before any result arrives', () => {
    const html = renderToStaticMarkup(<Canvas spec={{ ...spec, tiles: [{ id: 'k', kind: 'kpi' }, { id: 't', kind: 'table' }] }} results={{}} updating={() => false} onPick={() => {}} />)
    expect(html.match(/data-state="loading"/g)).toHaveLength(2)
  })
})

describe('ask panel replies', () => {
  const noop = () => {}
  it('a proposal lists what it would do and offers apply and cancel', () => {
    const html = renderToStaticMarkup(<Reply answer={{ kind: 'patch', patch: [{}], summary: 'Changes 1 dimension.', lines: ["Change dimension 'by_month' (grain: month → quarter)."], state: null, source: 'rules' }} busy={false} onChoose={noop} onApply={noop} onCancel={noop} />)
    expect(html).toContain('Changes 1 dimension.')
    expect(html).toContain('grain: month')
    expect(html).toContain('>Apply<')
    expect(html).toContain('>Cancel<')
    expect(html).not.toContain('proposed by the model')
  })
  it('says when the model proposed it', () => {
    const html = renderToStaticMarkup(<Reply answer={{ kind: 'patch', patch: [{}], summary: 'Adds 1 tile.', lines: [], state: null, source: 'model' }} busy={false} onChoose={noop} onApply={noop} onCancel={noop} />)
    expect(html).toContain('proposed by the model')
  })
  it('a question shows each choice as a button', () => {
    const html = renderToStaticMarkup(<Reply answer={{ kind: 'ask', question: 'How many?', choices: [{ label: 'Top 5', request: 'show top 5 product' }, { label: 'Top 10', request: 'show top 10 product' }] }} busy={false} onChoose={noop} onApply={noop} onCancel={noop} />)
    expect(html).toContain('How many?')
    expect(html.match(/<button/g)).toHaveLength(2)
  })
  it('a refusal is a sentence with no buttons', () => {
    const html = renderToStaticMarkup(<Reply answer={{ kind: 'none', message: 'No tile groups by date.' }} busy={false} onChoose={noop} onApply={noop} onCancel={noop} />)
    expect(html).toContain('No tile groups by date.')
    expect(html).not.toContain('<button')
  })
})

describe('export dialog', () => {
  const base = { views: 4, unavailable: [], megabytes: null, limit_megabytes: 50, rows: null, warning: null, allowed: true }
  it('a summary file says no rows are inside', () => {
    const html = renderToStaticMarkup(<Summary info={{ ...base, mode: 'aggregated', contains: ['Every tile as it shows now.', 'No rows of the data.'] }} />)
    expect(html).toContain('no rows of the data')
    expect(html).not.toContain('role="alert"')
  })
  it('a file with the data shows the row count, the size and the warning', () => {
    const html = renderToStaticMarkup(<Summary info={{ ...base, mode: 'include_data', rows: 1234, megabytes: 0.3, contains: ['1,234 rows of the data'], warning: 'Anyone who has this file can read every value in these rows.' }} />)
    expect(html).toContain('1,234 rows, about 0.3 MB (limit 50 MB)')
    expect(html).toContain('can read every value')
  })
  it('over the limit it says so, and lists what is not in the file', () => {
    const html = renderToStaticMarkup(<Summary info={{ ...base, mode: 'include_data', rows: 9, megabytes: 80, contains: [], allowed: false, unavailable: [{ filter: 'when', field: 'order_date', reason: 'Date ranges need the live dashboard.' }] }} />)
    expect(html).toContain('over the size limit')
    expect(html).toContain('order_date: Date ranges need the live dashboard.')
  })
})

describe('advanced analytics link', () => {
  it('opens a new tab for the dataset', () => {
    const open = vi.fn(() => ({})), assign = vi.fn()
    openStudio('abc 1', open, assign)
    expect(open).toHaveBeenCalledWith('/studio?dataset=abc%201', '_blank')
    expect(assign).not.toHaveBeenCalled()
  })
  it('falls back to this tab when the window is blocked', () => {
    const open = vi.fn(() => null), assign = vi.fn()
    openStudio('abc', open, assign)
    expect(assign).toHaveBeenCalledWith('/studio?dataset=abc')
  })
})

describe('the Spark failure notice', () => {
  it('offers Retry and the switch to DuckDB, and says how many tiles failed', () => {
    const html = renderToStaticMarkup(<EngineNotice failed={3} message="" onRetry={() => {}} onSwitch={() => {}} />)
    expect(html).toContain('Spark did not answer for 3 tiles.')
    expect(html).toContain('Retry')
    expect(html).toContain('Switch dashboard to DuckDB')
  })
  it('shows the refusal in place of the count when the server gave one', () => {
    const html = renderToStaticMarkup(<EngineNotice failed={0} message="'Rows' cannot run on Spark: the function timezone." onRetry={() => {}} onSwitch={() => {}} />)
    expect(html).toContain('cannot run on Spark')
  })
})

describe('the Power BI part of the export dialog', () => {
  it('names the project and keeps the download off until the server says it can be made', () => {
    const html = renderToStaticMarkup(<PowerBiPart dashboardId="d1" />)
    expect(html).toContain('Power BI project')
    expect(html).toMatch(/<button[^>]*disabled[^>]*>Download Power BI project/)
  })
})

describe('a tile that changed type', () => {
  it('does not draw the old type\'s result (a line made a table used to blank the page)', () => {
    const spec = { filters: [], dimensions: [], layout: [{ tile: 'l', x: 0, y: 0, w: 6, h: 3 }], tiles: [{ id: 'l', kind: 'table', title: 'Orders' }] } as unknown as Spec
    const html = renderToStaticMarkup(<Canvas spec={spec} results={{ l: line }} updating={() => false} onPick={() => {}} />)
    expect(html).toContain('Loading')
  })
})
