import type { ProductionRun } from '../api/client'
import { addDays, dayRange, daysBetween, weekday } from './dates'

/** Back-to-back production of one item on one line. `start` and `end` count days from the timeline's first day. */
export interface Campaign {
  itemId: string
  start: number
  end: number
  qty: number
  firstDay: string
  lastDay: string
}

export function buildCampaigns(runs: ProductionRun[], from: string) {
  const cells = new Map<string, ProductionRun[]>()
  for (const run of runs) {
    const key = `${run.line_id}|${run.day}`
    cells.set(key, [...(cells.get(key) ?? []), run])
  }

  const lines = new Map<string, Campaign[]>()
  for (const cell of [...cells.values()].sort((a, b) => a[0].day.localeCompare(b[0].day))) {
    const { line_id, day } = cell[0]
    const campaigns = lines.get(line_id) ?? []
    lines.set(line_id, campaigns)
    const offset = daysBetween(from, day)
    cell.forEach((run, i) => {
      const last = campaigns[campaigns.length - 1]
      const start = offset + i / cell.length
      const end = offset + (i + 1) / cell.length
      if (last?.itemId === run.item_id && last.end === start) {
        last.end = end
        last.qty += run.qty
        last.lastDay = day
      } else {
        campaigns.push({ itemId: run.item_id, start, end, qty: run.qty, firstDay: day, lastDay: day })
      }
    })
  }
  return lines
}

export const mondaysIn = (from: string, days: number) => dayRange(from, addDays(from, days - 1)).filter((day) => weekday(day) === 'Mon')
