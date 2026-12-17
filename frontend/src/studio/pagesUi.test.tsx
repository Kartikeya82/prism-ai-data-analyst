import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import Canvas from './Canvas'
import PageTabs from './PageTabs'
import TooltipCard from './TooltipCard'
import type { Spec, StudioState, Tooltip } from './types'

vi.mock('../components/ChartPanel', () => ({ PlotFigure: () => null }))

// What the pages show, as markup: tabs for ordinary pages only, Back on a detail page, "Open details" once a value is
// picked on a tile that has a detail page, and a tooltip card of the numbers the backend sent.

const spec = {
  filters: [],
  dimensions: [{ id: 'by_region', field: 'region' }],
  pages: [
    { id: 'overview', title: 'Overview', kind: 'page' },
    { id: 'second', title: 'Second', kind: 'page' },
    { id: 'details', title: 'Region details', kind: 'detail', field: 'region' },
    { id: 'tip', title: 'Tip', kind: 'tooltip', field: 'region' },
  ],
  layout: [{ tile: 'regions', x: 0, y: 0, w: 6, h: 3 }],
  tiles: [{ id: 'regions', kind: 'bar', dimension: 'by_region', measure: 'revenue', title: 'Revenue by region', tooltip: 'tip' }],
} as unknown as Spec
const idle: StudioState = { filters: {}, selections: {} }

describe('page tabs', () => {
  it('lists the ordinary pages as tabs, the open one selected, and no detail or tooltip tab', () => {
    const html = renderToStaticMarkup(<PageTabs spec={spec} state={{ ...idle, page: 'second' }} onAction={() => {}} />)
    expect(html).toContain('Overview')
    expect(html).toMatch(/aria-selected="true"[^>]*>Second/)
    expect(html).not.toContain('Region details')
    expect(html).not.toContain('Tip')
  })
  it('a detail page has a Back button and its name instead of tabs', () => {
    const drilled: StudioState = { ...idle, page: 'details', drill: { tile: 'regions', values: ['North'], from_page: 'overview' } }
    const html = renderToStaticMarkup(<PageTabs spec={spec} state={drilled} onAction={() => {}} />)
    expect(html).toContain('Back')
    expect(html).toContain('Region details')
    expect(html).not.toContain('role="tablist"')
  })
  it('an old spec with no pages is one page', () => {
    const html = renderToStaticMarkup(<PageTabs spec={{ ...spec, pages: undefined }} state={idle} onAction={() => {}} />)
    expect(html).toContain('Page 1')
  })
})

describe('open details', () => {
  const pages = { selections: {} as Record<string, string[]>, onDrill: () => {}, onHover: () => {} }
  it('is offered only once a value is picked', () => {
    expect(renderToStaticMarkup(<Canvas spec={spec} results={{}} updating={() => false} onPick={() => {}} pages={pages} />)).not.toContain('Open details')
    const picked = { ...pages, selections: { regions: ['North'] } }
    expect(renderToStaticMarkup(<Canvas spec={spec} results={{}} updating={() => false} onPick={() => {}} pages={picked} />)).toContain('Open details')
  })
})

describe('tooltip card', () => {
  const data = {
    page: { id: 'tip', title: 'Region tooltip' },
    tiles: {
      t_total: { tile_id: 't_total', kind: 'kpi', title: 'Revenue', status: 'done', level: 'Verified', checks: [], display: '$1,200' },
      t_orders: { tile_id: 't_orders', kind: 'kpi', title: 'Orders', status: 'done', level: 'Verified', checks: [], display: '34' },
    },
  } as unknown as Tooltip
  it('shows the formatted numbers the backend worked out', () => {
    const html = renderToStaticMarkup(<TooltipCard label="North" at={{ x: 10, y: 20 }} data={data} />)
    expect(html).toContain('Region tooltip')
    expect(html).toContain('$1,200')
    expect(html).toContain('34')
  })
  it('says it is loading before they arrive', () => {
    expect(renderToStaticMarkup(<TooltipCard label="North" at={{ x: 0, y: 0 }} />)).toContain('Loading')
  })
})
