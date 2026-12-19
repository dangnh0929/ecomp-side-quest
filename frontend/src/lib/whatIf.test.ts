import { describe, expect, test } from 'vitest'
import type { DailySummary } from '../api/client'
import { NO_WHAT_IFS, pruneWhatIf, upsert, whatIfCount } from './whatIf'

describe('what-if overrides', () => {
  test('upsert keeps one override per target, replacing in place', () => {
    const list = [
      { order_id: 'ORD001', extra_days: 1 },
      { order_id: 'ORD002', extra_days: 2 },
    ]

    expect(upsert(list, { order_id: 'ORD001', extra_days: 5 }, 'order_id')).toEqual([
      { order_id: 'ORD001', extra_days: 5 },
      { order_id: 'ORD002', extra_days: 2 },
    ])
    expect(upsert(list, { order_id: 'ORD003', extra_days: 1 }, 'order_id')).toHaveLength(3)
  })

  test('prune drops overrides for POs no longer inbound, arrivals already past and orders not yet received', () => {
    const summary = {
      current_day: '2026-12-24',
      orders: [{ order_id: 'ORD001' }],
      inbound_pos: [{ po_id: 'PO0006' }, { po_id: 'PO0057' }],
    } as DailySummary
    const whatIf = {
      delay_overrides: [
        { po_id: 'PO0006', new_eta_day: '2027-01-03' },
        { po_id: 'PO0001', new_eta_day: '2027-01-03' },
        { po_id: 'PO0057', new_eta_day: '2026-12-16' },
      ],
      deadline_extensions: [{ order_id: 'ORD002', extra_days: 2 }],
      weight_overrides: [{ order_id: 'ORD001', multiplier: 2 }],
    }

    const pruned = pruneWhatIf(whatIf, summary)

    expect(pruned).toEqual({
      delay_overrides: [{ po_id: 'PO0006', new_eta_day: '2027-01-03' }],
      deadline_extensions: [],
      weight_overrides: [{ order_id: 'ORD001', multiplier: 2 }],
    })
    expect(whatIfCount(pruned)).toBe(2)
    expect(whatIfCount(NO_WHAT_IFS)).toBe(0)
  })
})
