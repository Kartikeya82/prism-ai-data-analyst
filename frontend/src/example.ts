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
