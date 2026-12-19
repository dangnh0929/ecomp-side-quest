import type { ProductionRun } from '../api/client'
import { dayRange } from './dates'

interface GanttRow {
  lineId: string
  cells: Record<string, ProductionRun[]>
}

export function buildGantt(runs: ProductionRun[], lineIds: string[], firstDay: string) {
  const span = [firstDay, ...runs.map((run) => run.day)].sort()
  const extraLines = [...new Set(runs.map((run) => run.line_id))].filter((id) => !lineIds.includes(id)).sort()
  const rows: GanttRow[] = [...lineIds, ...extraLines].map((lineId) => ({ lineId, cells: {} }))
  const byLine = new Map(rows.map((row) => [row.lineId, row.cells]))
  for (const run of runs) {
    const cells = byLine.get(run.line_id)!
    cells[run.day] = [...(cells[run.day] ?? []), run]
  }
  return { days: dayRange(span[0], span[span.length - 1]), rows }
}
