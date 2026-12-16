import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import Canvas, { placements } from './Canvas'
import { barFigure, lineFigure } from './figures'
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
