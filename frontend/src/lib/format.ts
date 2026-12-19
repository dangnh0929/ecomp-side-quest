import type { PlanKpis } from '../api/client'

const INT = new Intl.NumberFormat('en-US')
const WHOLE = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })
const ONE_DECIMAL = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 })

export const int = (value: number) => INT.format(value)

export const money = (value: number, currency: string) => `${WHOLE.format(value)} ${currency}`

const pct = (share: number) => `${ONE_DECIMAL.format(share * 100)}%`

export const hours = (seconds: number | null) => (seconds == null ? '—' : `${ONE_DECIMAL.format(seconds / 3600)} h`)

export const signedDays = (days: number) => (days > 0 ? `+${days} d` : `${days} d`)

export interface KpiRow {
  key: keyof PlanKpis
  label: string
  better: 'lower' | 'higher'
  format: (value: number, currency: string) => string
}

export const KPI_ROWS: KpiRow[] = [
  { key: 'total_cost', label: 'Total cost', better: 'lower', format: money },
  { key: 'changeover_cost', label: 'Changeover cost', better: 'lower', format: money },
  { key: 'late_penalty_cost', label: 'Late-penalty cost', better: 'lower', format: money },
  { key: 'holding_cost', label: 'Holding cost', better: 'lower', format: money },
  { key: 'changeover_count', label: 'Changeovers', better: 'lower', format: int },
  { key: 'on_time_rate', label: 'On-time rate', better: 'higher', format: pct },
]

export function formatDelta(row: KpiRow, delta: number, currency: string) {
  const sign = delta > 0 ? '+' : delta < 0 ? '−' : ''
  const size = Math.abs(delta)
  return row.key === 'on_time_rate' ? `${sign}${ONE_DECIMAL.format(size * 100)} pp` : `${sign}${row.format(size, currency)}`
}

export const deltaTone = (row: KpiRow, delta: number) =>
  delta === 0 ? 'text-ink-3' : (delta < 0) === (row.better === 'lower') ? 'text-good' : 'text-bad'
