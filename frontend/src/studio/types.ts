// What the Studio API sends. A finished tile carries numbers and the words to show for them:
// the backend formats every value, so a tile and an export always agree.

export type Check = { name: string; ok: boolean; detail: string }

export type TileResult = {
  tile_id: string
  kind: 'kpi' | 'bar' | 'line' | 'table'
  title: string
  status: 'done' | 'failed' | 'cancelled'
  level: string
  checks: Check[]
  error?: string
  method?: string // how the numbers are worked out, in words
  sql?: string
  engine?: string
  dataset_version?: string
  note?: string // kpi: why the value is n/a
  notes?: string[] // table
  value?: number | null // kpi
  rows?: (string | number | null)[][] // bar, line: [label, value]; table: [label, ...values]
  display?: string | string[] | string[][] // kpi, bar and line, table
  reasons?: (string | null)[] // bar, line: why a value is n/a
  highlight?: string[]
  empty?: { message: string; active: string[] } // nothing matched the filters and selections
  columns?: { id: string; title: string }[] // table
}

export type Run = {
  status: 'running' | 'done' | 'failed' | 'cancelled'
  planned?: number // queries the plan needed
  queries?: number // queries that actually ran
  tiles: Record<string, TileResult>
  engine: string
  dataset_version: string
  error?: string
  note?: string // set when the dashboard was switched to a different engine
}

export type SpecTile = { id: string; kind: TileResult['kind']; title?: string; dimension?: string; measure?: string; measures?: string[]; date?: string }
export type Place = { tile: string; x: number; y: number; w: number; h: number }
export type SpecFilter = { id: string; field: string; kind: 'category' | 'date'; applies_to?: string[] }
export type Spec = {
  filters: SpecFilter[]
  dimensions: { id: string; field: string; grain?: string }[]
  tiles: SpecTile[]
  layout: Place[]
}
export type Dashboard = {
  id: string
  spec: Spec
  compatibility: { state: string; missing: string[]; added: string[]; retyped: string[] }
  dataset_version: string
  engine: string
  can_undo: boolean
  can_redo: boolean
  lock: { held_by_another_window: boolean }
}
export type DateRange = { start?: string; end?: string }
export type FilterValue = string[] | DateRange
export type StudioState = { filters: Record<string, FilterValue>; selections: Record<string, string[]>; grain?: string }
export type Choices = { values?: string[]; truncated?: boolean; min?: string; max?: string }

// What POST /dashboards/{id}/ask answers. Nothing is changed until a proposal is applied.
export type Proposal = { kind: 'patch'; patch: unknown[]; summary: string; lines: string[]; state: { filters: Record<string, FilterValue> } | null; source: 'rules' | 'model' }
export type Question = { kind: 'ask'; question: string; choices: { label: string; request: string }[] }
export type Nothing = { kind: 'none'; message: string }
export type Answer = Proposal | Question | Nothing
