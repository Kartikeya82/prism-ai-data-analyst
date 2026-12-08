// Computed from data/retail_sales.csv (raw file, duplicates included). Nothing here is live.
export const QUESTION = 'Show me total revenue by region'

export const REGIONS = [
  { name: 'West', rows: 12539, revenue: 22581340.58, color: 'var(--series-1)' },
  { name: 'East', rows: 12402, revenue: 18308802.19, color: 'var(--series-2)' },
  { name: 'North', rows: 12545, revenue: 17128540.13, color: 'var(--series-3)' },
  { name: 'South', rows: 12514, revenue: 13361337.72, color: 'var(--series-4)' },
]

export const TOTAL = REGIONS.reduce((sum, region) => sum + region.revenue, 0)

export const SQL = `SELECT region, COUNT(*) AS rows, SUM(revenue) AS revenue
FROM data
GROUP BY region
ORDER BY revenue DESC`

export const COLUMNS = [
  ['order_date', 'datetime'],
  ['product_category', 'categorical'],
  ['product_name', 'categorical'],
  ['region', 'categorical'],
  ['sales_rep', 'categorical'],
  ['units_sold', 'numeric'],
  ['unit_price', 'numeric'],
  ['revenue', 'numeric'],
  ['discount_pct', 'numeric'],
  ['customer_segment', 'categorical'],
  ['returned', 'boolean'],
]

export const millions = (value: number) => `${(value / 1e6).toFixed(1)}M`
export const share = (value: number) => `${((value / TOTAL) * 100).toFixed(1)}%`

// The looping preview on the landing page. Both scenes are computed from data/retail_sales.csv.
const SERIES = ['var(--series-1)', 'var(--series-2)', 'var(--series-3)', 'var(--series-4)']
const count = new Intl.NumberFormat('en-US')

export type Scene = {
  question: string
  headline: string
  metrics: { label: string; value: number; format: (n: number) => string }[]
  title: string
  bars: { name: string; value: number; color: string }[]
  ticks: number[]
  tickLabel: (n: number) => string
  valueLabel: (n: number) => string
  table: { head: string[]; rows: (string | number)[][] }
  sql: string
  method: string
  recounted: boolean // whether Prism would recount this query
  reply: string
  centre: string
}

const ROWS = { West: 12539, East: 12402, North: 12545, South: 12514 } as Record<string, number>
const RETURNS = [
  ['North', 903],
  ['West', 897],
  ['East', 836],
  ['South', 827],
] as const
const RETURNS_TOTAL = RETURNS.reduce((sum, [, n]) => sum + n, 0)

export const SCENES: Scene[] = [
  {
    question: QUESTION,
    headline: `${REGIONS[0].name} leads with ${millions(REGIONS[0].revenue)}, ${share(REGIONS[0].revenue)} of ${millions(TOTAL)} total revenue.`,
    metrics: [
      { label: 'Total revenue', value: TOTAL, format: millions },
      { label: 'Rows analysed', value: 50000, format: (n) => count.format(Math.round(n)) },
      { label: `${REGIONS[0].name} share`, value: (REGIONS[0].revenue / TOTAL) * 100, format: (n) => `${n.toFixed(1)}%` },
    ],
    title: 'Revenue by region',
    bars: REGIONS.map((r) => ({ name: r.name, value: r.revenue, color: r.color })),
    ticks: [25e6, 20e6, 15e6, 10e6, 5e6, 0],
    tickLabel: (n) => `${n / 1e6}M`,
    valueLabel: millions,
    table: { head: ['Region', 'Rows', 'Revenue'], rows: REGIONS.map((r) => [r.name, count.format(r.rows), r.revenue.toLocaleString('en-US', { minimumFractionDigits: 2 })]) },
    sql: SQL,
    method: 'Example method: a SQL GROUP BY over the demo file, including its 500 duplicate rows.',
    recounted: true,
    reply: `${REGIONS[0].name} has the highest revenue at ${millions(REGIONS[0].revenue)}. The chart, method and query are in the workspace.`,
    centre: millions(TOTAL),
  },
  {
    question: 'Which region has the most returns?',
    headline: `${RETURNS[0][0]} has the most returns: ${RETURNS[0][1]} of ${count.format(RETURNS_TOTAL)}, ${((RETURNS[0][1] / RETURNS_TOTAL) * 100).toFixed(1)}%.`,
    metrics: [
      { label: 'Total returns', value: RETURNS_TOTAL, format: (n) => count.format(Math.round(n)) },
      { label: 'Rows analysed', value: 50000, format: (n) => count.format(Math.round(n)) },
      { label: `${RETURNS[0][0]} share`, value: (RETURNS[0][1] / RETURNS_TOTAL) * 100, format: (n) => `${n.toFixed(1)}%` },
    ],
    title: 'Returns by region',
    bars: RETURNS.map(([name, value], i) => ({ name, value, color: SERIES[i] })),
    ticks: [1000, 800, 600, 400, 200, 0],
    tickLabel: (n) => String(n),
    valueLabel: (n) => String(n),
    table: { head: ['Region', 'Rows', 'Returns'], rows: RETURNS.map(([name, n]) => [name, count.format(ROWS[name]), n]) },
    sql: `SELECT region, COUNT(*) AS rows,
       COUNT(*) FILTER (WHERE returned) AS returns
FROM data
GROUP BY region
ORDER BY returns DESC`,
    method: 'Example method: a SQL GROUP BY over the demo file, counting the rows where returned is true.',
    recounted: false,
    reply: `${RETURNS[0][0]} has the most returns, ${RETURNS[0][1]} of ${count.format(RETURNS_TOTAL)}. The rates are close: about 7% in every region.`,
    centre: count.format(RETURNS_TOTAL),
  },
]
