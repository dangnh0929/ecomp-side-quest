import { describe, expect, it } from 'vitest'
import { deltaTone, formatDelta, KPI_ROWS } from './format'

const row = (key: string) => KPI_ROWS.find((r) => r.key === key)!

describe('KPI deltas', () => {
  it('formats money and rate changes with their sign', () => {
    expect(formatDelta(row('total_cost'), -17000, 'USD')).toBe('−17,000 USD')
    expect(formatDelta(row('changeover_count'), 2, 'USD')).toBe('+2')
    expect(formatDelta(row('on_time_rate'), 0.125, 'USD')).toBe('+12.5 pp')
    expect(formatDelta(row('holding_cost'), 0, 'USD')).toBe('0 USD')
  })

  it('colours a change by whether it is an improvement', () => {
    expect(deltaTone(row('total_cost'), -1)).toBe('text-good')
    expect(deltaTone(row('total_cost'), 1)).toBe('text-bad')
    expect(deltaTone(row('on_time_rate'), 0.1)).toBe('text-good')
    expect(deltaTone(row('on_time_rate'), -0.1)).toBe('text-bad')
    expect(deltaTone(row('total_cost'), 0)).toBe('text-ink-3')
  })
})
