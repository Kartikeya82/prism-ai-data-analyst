// What the Studio API sends. A finished tile carries numbers and the words to show for them:
// the backend formats every value, so a tile and an export always agree.

export type Check = { name: string; ok: boolean; detail: string }

export type TileKind = 'kpi' | 'bar' | 'line' | 'table' | 'stacked_bar' | 'stacked_bar_100' | 'area' | 'stacked_area' | 'combo' | 'pie' | 'donut' | 'histogram' | 'matrix' | 'heatmap' | 'scatter' | 'waterfall' | 'funnel' | 'treemap' | 'small_multiples' | 'gauge' | 'box_plot' | 'bullet' | 'sankey'
// A cell's conditional formatting, worked out by the backend: a background, and a data bar as a fraction of the cell.
export type CellStyle = { background?: string; bar?: number; bar_color?: string } | null

export type TileResult = {
  tile_id: string
  kind: TileKind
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
  styles?: CellStyle[][] // table and matrix with rules: one entry per cell, as `display`
  // the new charts (Week 11)
  categories?: string[] // stacked bars and areas: the groups along the axis
  series?: { label: string; values: number[]; display: string[]; shares?: number[] }[] // stacks: one part of each group
  totals?: number[]
  shares?: number[] // pie, donut: each slice's share of the whole
  share_display?: string[]
  parts?: { measure: string; type: 'bar' | 'line'; axis: 'left' | 'right' }[] // combo
  names?: string[] // combo: what each measure is called
  bins?: { low: number; high: number; count: number; label: string }[] // histogram
  axis_title?: string // histogram: the field and the bin width
  measure?: string // matrix, heatmap: the measure in every cell
  row_labels?: string[] // matrix, heatmap
  column_labels?: string[]
  cells?: (number | null)[][]
  points?: [string, number, number][] // scatter: label, x, y
  x_display?: string[]
  y_display?: string[]
  x_title?: string
  y_title?: string
  sampled?: boolean
  // the advanced charts (Week 12)
  steps?: { label: string; value: number; display: string; kind: 'start' | 'step' | 'end' }[] // waterfall: start total, one change per group, end total
  stages?: { label: string; value: number | null; display: string; of_first: number | null; of_first_display: string; of_previous: number | null; of_previous_display: string }[] // funnel
  tree?: { label: string; value: number; display: string; share: number | null; share_display: string; groups?: number }[] // treemap; "Other" carries `groups`
  panel_kind?: 'line' | 'bar' // small multiples: `series` are the panels
  target?: number // gauge
  target_display?: string | string[] // gauge: one text; bullet: one per row
  target_name?: string
  reach?: number | (number | null)[] // gauge: actual over target; bullet: one per row
  reach_display?: string | string[]
  axis?: [number, number] // gauge: the dial's ends
  boxes?: { label: string; n: number; min: number; q1: number; median: number; q3: number; max: number; mean: number; display: Record<string, string> }[]
  field?: string // box plot
  targets?: number[] // bullet
  actual_name?: string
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

export type SpecTile = { page?: string; tooltip?: string; id: string; kind: TileKind; title?: string; dimension?: string; measure?: string; measures?: string[]; date?: string; series?: string; field?: string; periods?: { label?: string; start: string; end: string }[]; stages?: string[]; target?: number; studio_only?: boolean }
export type Place = { tile: string; x: number; y: number; w: number; h: number }
export type SpecFilter = { id: string; field: string; kind: 'category' | 'date'; applies_to?: string[] }
// A page is a screen of tiles. A detail page opens from a value of its `field` ("Open details"); a tooltip page
// is shown when the pointer rests on such a value. A page's own filters reach its tiles only.
export type SpecPage = { id: string; title?: string; kind?: 'page' | 'detail' | 'tooltip'; field?: string | null; filters?: SpecFilter[] }
export type Hierarchy = { id: string; levels: string[] }
// A linked lookup table (spec version 3): its fields are used as `alias.column`. Many rows of the main dataset to one row of it.
export type LinkedTable = { alias: string; dataset_id: string; version: string; columns: { name: string; type: string }[] }
export type SpecRelationship = { main_column: string; table: string; column: string }
export type Spec = {
  tables?: LinkedTable[]
  relationships?: SpecRelationship[]
  measures?: { id: string; op: string }[]
  pages?: SpecPage[]
  hierarchies?: Hierarchy[]
  filters: SpecFilter[]
  dimensions: { id: string; field: string; grain?: string }[]
  tiles: SpecTile[]
  layout: Place[]
}
export type Dashboard = {
  id: string
  spec: Spec
  compatibility: { state: string; missing: string[]; added: string[]; retyped: string[]; tables?: { alias: string; state: string; version_changed: boolean }[] }
  dataset_version: string
  engine: string
  can_undo: boolean
  can_redo: boolean
  lock: { held_by_another_window: boolean }
}
export type DateRange = { start?: string; end?: string }
export type FilterValue = string[] | DateRange
// "Open details" on a value: the detail page is the state's page, filtered to these values of `tile`'s dimension.
export type Drill = { tile: string; values: string[]; from_page: string }
export type StudioState = { filters: Record<string, FilterValue>; selections: Record<string, string[]>; grain?: string; page?: string; drill?: Drill }
export type Choices = { values?: string[]; truncated?: boolean; min?: string; max?: string }

// What POST /dashboards/{id}/ask answers. Nothing is changed until a proposal is applied.
export type Proposal = { kind: 'patch'; patch: unknown[]; summary: string; lines: string[]; state: { filters: Record<string, FilterValue> } | null; source: 'rules' | 'model' }
export type Question = { kind: 'ask'; question: string; choices: { label: string; request: string }[] }
export type Nothing = { kind: 'none'; message: string }
export type Answer = Proposal | Question | Nothing

// What POST /hierarchies/check answers: whether every child value belongs to one parent value, and the rows that break it.
export type HierarchyPair = { parent: string; child: string; ok: boolean; breaking: { child: string; parents: string[] }[]; more: boolean }
export type HierarchyCheck = { ok: boolean; levels: string[]; pairs: HierarchyPair[]; reasons: string[] }
// What POST /dashboards/{id}/tooltip answers: the tooltip page's tiles for one hovered value.
export type Tooltip = { page: { id: string; title: string }; tiles: Record<string, TileResult> }

// What POST /relationships/suggest answers: a possible link from a main dataset's column to a lookup dataset's column,
// with its check (why it is refused, the duplicate keys, the main rows that match no lookup row) and what was decided.
export type LinkEnd = { dataset_id: string; column: string }
export type LinkCheck = {
  ok: boolean
  reasons: string[]
  cardinality: 'many_to_one' | 'one_to_one' | null
  main: LinkEnd & { name: string; rows?: number }
  lookup: LinkEnd & { name: string; rows?: number }
  duplicates: { keys: { key: string; rows: number }[]; total: number; more: number; at_least: boolean } | null
  orphans: { total: number; matched: number; unknown: number; missing_key: number; unmatched_key_rows: number; keys: { key: string; rows: number }[]; key_total: number; more: number; adds_up: boolean } | null
}
export type LinkSuggestion = { id: string | null; decision: 'proposed' | 'accepted' | 'rejected'; main: LinkEnd; lookup: LinkEnd; check: LinkCheck }
