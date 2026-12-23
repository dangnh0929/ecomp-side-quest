import { describe, expect, test } from 'vitest'
import type { ProductionRun } from '../api/client'
import { buildCampaigns, mondaysIn } from './timeline'

const run = (line_id: string, day: string, item_id: string, qty = 100): ProductionRun => ({ line_id, day, item_id, qty, changeover: false })

describe('buildCampaigns', () => {
  test('joins back-to-back days of the same item into one campaign and adds up the units', () => {
    const campaigns = buildCampaigns([run('FG_L1', '2026-12-22', 'TV55_STD', 300), run('FG_L1', '2026-12-23', 'TV55_STD', 200)], '2026-12-21')

    expect(campaigns.get('FG_L1')).toEqual([{ itemId: 'TV55_STD', start: 1, end: 3, qty: 500, firstDay: '2026-12-22', lastDay: '2026-12-23' }])
  })

  test('splits a day evenly between its runs, in production order', () => {
    const campaigns = buildCampaigns([run('FG_L1', '2026-12-21', 'TV43_ECO'), run('FG_L1', '2026-12-21', 'TV55_VIP')], '2026-12-21')

    expect(campaigns.get('FG_L1')!.map((c) => [c.itemId, c.start, c.end])).toEqual([
      ['TV43_ECO', 0, 0.5],
      ['TV55_VIP', 0.5, 1],
    ])
  })

  test('joins across a split day only when the item is next to itself', () => {
    const campaigns = buildCampaigns(
      [run('FG_L1', '2026-12-21', 'TV43_ECO'), run('FG_L1', '2026-12-21', 'TV55_VIP'), run('FG_L1', '2026-12-22', 'TV55_VIP'), run('FG_L1', '2026-12-23', 'TV43_ECO')],
      '2026-12-21',
    )

    expect(campaigns.get('FG_L1')!.map((c) => [c.itemId, c.start, c.end])).toEqual([
      ['TV43_ECO', 0, 0.5],
      ['TV55_VIP', 0.5, 2],
      ['TV43_ECO', 2, 3],
    ])
  })

  test('an idle day ends a campaign, and lines stay apart', () => {
    const campaigns = buildCampaigns([run('FG_L1', '2026-12-23', 'TV43_ECO'), run('FG_L1', '2026-12-21', 'TV43_ECO'), run('SF_L1', '2026-12-22', 'TV43_ECO')], '2026-12-21')

    expect(campaigns.get('FG_L1')!.map((c) => [c.start, c.end])).toEqual([
      [0, 1],
      [2, 3],
    ])
    expect(campaigns.get('SF_L1')).toHaveLength(1)
  })
})

test('mondaysIn lists the Mondays of a range', () => {
  expect(mondaysIn('2026-12-22', 14)).toEqual(['2026-12-28', '2027-01-04'])
})
