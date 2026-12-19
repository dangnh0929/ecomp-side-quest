import { describe, expect, test } from 'vitest'
import type { ProductionRun } from '../api/client'
import { buildGantt } from './gantt'

const run = (line_id: string, day: string, item_id: string, changeover = false): ProductionRun => ({
  line_id,
  day,
  item_id,
  qty: 100,
  changeover,
})

describe('buildGantt', () => {
  test('groups runs by line and day in production order', () => {
    const first = run('FG_L1', '2026-12-15', 'TV65_VIP')
    const second = run('FG_L1', '2026-12-15', 'TV55_VIP', true)

    const gantt = buildGantt([first, second], ['SF_L1', 'FG_L1'], '2026-12-14')

    expect(gantt.days).toEqual(['2026-12-14', '2026-12-15'])
    expect(gantt.rows.map((row) => row.lineId)).toEqual(['SF_L1', 'FG_L1'])
    expect(gantt.rows[1].cells['2026-12-15']).toEqual([first, second])
    expect(gantt.rows[0].cells['2026-12-15']).toBeUndefined()
  })

  test('appends lines the scenario does not list and widens the range to every run', () => {
    const early = run('FG_L9', '2026-12-12', 'TV43_ECO')

    const gantt = buildGantt([early], ['FG_L1'], '2026-12-14')

    expect(gantt.rows.map((row) => row.lineId)).toEqual(['FG_L1', 'FG_L9'])
    expect(gantt.days).toEqual(['2026-12-12', '2026-12-13', '2026-12-14'])
  })

  test('with no runs shows only the first day', () => {
    expect(buildGantt([], ['FG_L1'], '2026-12-14').days).toEqual(['2026-12-14'])
  })
})
