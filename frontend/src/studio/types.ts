// What the Studio API sends. A finished tile carries numbers and the words to show for them:
// the backend formats every value, so a tile and an export always agree.

export type Check = { name: string; ok: boolean; detail: string }

export type TileResult = {
  tile_id: string
  kind: 'kpi' | 'bar' | 'line' | 'table'
  title: string
  status: 'done' | 'failed'
  level: string
  checks: Check[]
  error?: string
  note?: string // kpi: why the value is n/a
  notes?: string[] // table
  value?: number | null // kpi
  rows?: (string | number | null)[][] // bar, line: [label, value]; table: [label, ...values]
  display?: string | string[] | string[][] // kpi, bar and line, table
  reasons?: (string | null)[] // bar, line: why a value is n/a
  highlight?: string[]
  columns?: { id: string; title: string }[] // table
}

export type Run = {
  status: 'running' | 'done' | 'failed'
  tiles: Record<string, TileResult>
  engine: string
  dataset_version: string
  error?: string
}

export type SpecTile = { id: string; kind: TileResult['kind']; title?: string; dimension?: string }
export type Place = { tile: string; x: number; y: number; w: number; h: number }
export type Spec = {
  filters: { id: string; field: string; kind: string }[]
  dimensions: { id: string; field: string; grain?: string }[]
  tiles: SpecTile[]
  layout: Place[]
}
export type Dashboard = {
  id: string
  spec: Spec
  compatibility: { state: string; missing: string[] }
  dataset_version: string
  engine: string
}
export type StudioState = { filters: Record<string, string[]>; selections: Record<string, string[]>; grain?: string }
