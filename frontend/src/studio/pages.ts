import type { Spec, SpecFilter, SpecPage, SpecTile } from './types'

// Pages (Studio v2, Week 13): the same rules as backend/studio/pages.py. A spec saved by an older Studio may
// have no pages at all; it is one page with every tile on it.

const FIRST: SpecPage = { id: 'page1', title: 'Page 1', kind: 'page' }
export const pagesOf = (spec: Spec): SpecPage[] => (spec.pages?.length ? spec.pages : [FIRST])
export const firstPage = (spec: Spec): string => pagesOf(spec)[0].id
export const pageOf = (spec: Spec, tile: SpecTile): string => tile.page ?? firstPage(spec)
export const kindOf = (page: SpecPage) => page.kind ?? 'page'

// The tabs: ordinary pages only. A detail page opens from a value; a tooltip appears on hover.
export const tabs = (spec: Spec): SpecPage[] => pagesOf(spec).filter((p) => kindOf(p) === 'page')

// The dashboard's filters, then each page's.
export const allFilters = (spec: Spec): SpecFilter[] => [...spec.filters, ...pagesOf(spec).flatMap((p) => p.filters ?? [])]

// The filters on show on a page: the dashboard's and the page's own.
export const filtersOn = (spec: Spec, page: string): SpecFilter[] => [...spec.filters, ...(pagesOf(spec).find((p) => p.id === page)?.filters ?? [])]

// The spec as one page sees it: its tiles and their places only, so the canvas draws that page.
export function pageView(spec: Spec, page: string): Spec {
  const tiles = spec.tiles.filter((t) => pageOf(spec, t) === page)
  const ids = new Set(tiles.map((t) => t.id))
  return { ...spec, tiles, layout: spec.layout.filter((p) => ids.has(p.tile)) }
}

// The layout of the whole dashboard after one page's layout changed.
export const withPageLayout = (spec: Spec, page: string, layout: Spec['layout']): Spec['layout'] => {
  const here = new Set(spec.tiles.filter((t) => pageOf(spec, t) === page).map((t) => t.id))
  return [...spec.layout.filter((p) => !here.has(p.tile)), ...layout]
}

// The detail pages a value of this tile can open: those filtered to the column the tile groups.
export function detailPagesFor(spec: Spec, tile: SpecTile): SpecPage[] {
  const dimension = spec.dimensions.find((d) => d.id === tile.dimension)
  if (!dimension || dimension.grain) return []
  return pagesOf(spec).filter((p) => kindOf(p) === 'detail' && p.field === dimension.field)
}
