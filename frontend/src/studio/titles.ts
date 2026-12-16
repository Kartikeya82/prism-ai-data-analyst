import type { Spec, SpecTile } from './types'

const GRAINS = 'month|quarter|year'

// A tile's title is written when the dashboard is made ("Total revenue by month"). When the person
// switches the grain, a title that names the grain follows it, so the title never contradicts the chart.
export function tileTitle(tile: SpecTile, spec: Spec, grain?: string): string {
  const title = tile.title || tile.id
  const dimension = spec.dimensions.find((d) => d.id === tile.dimension)
  if (!grain || !dimension?.grain) return title
  return title.replace(new RegExp(` by (${GRAINS})$`), ` by ${grain}`)
}
