import { ArrowLeftRight } from 'lucide-react'
import type { CSSProperties } from 'react'
import type { LineView, ProductionRun } from '../api/client'
import { shortDay, weekday } from '../lib/dates'
import { int } from '../lib/format'
import { buildGantt } from '../lib/gantt'
import { itemColor, itemFamily } from '../lib/items'
import { Lamp } from './ui'

const HATCH: CSSProperties = { backgroundImage: 'repeating-linear-gradient(135deg, currentColor 0 1.5px, transparent 1.5px 4px)' }

const runTitle = (run: ProductionRun) =>
  `${run.item_id} × ${run.qty} on ${run.line_id}, ${run.day}` +
  (run.order_id ? ` for ${run.order_id}` : '') +
  (run.changeover ? ' (changeover before this run)' : '')

function Block({ run }: { run: ProductionRun }) {
  const swatch = itemColor(run.item_id)
  return (
    <div
      title={runTitle(run)}
      className={`relative flex h-7 items-center gap-1.5 overflow-hidden rounded-md border pr-2 text-xs whitespace-nowrap ${run.changeover ? 'pl-3' : 'pl-2'}`}
      style={{ background: swatch.background, borderColor: swatch.border, color: swatch.text }}
    >
      {run.changeover && (
        <>
          <span aria-hidden className="absolute inset-y-0 left-0 w-1.5 opacity-60" style={HATCH} />
          <ArrowLeftRight size={12} strokeWidth={1.5} aria-label="changeover" className="shrink-0" />
        </>
      )}
      <span className="font-mono">{run.item_id}</span>
      <span className="ml-auto pl-1 font-mono tabular-nums opacity-75">{int(run.qty)}</span>
    </div>
  )
}

export function Gantt({ runs, lines, firstDay }: { runs: ProductionRun[]; lines: LineView[]; firstDay: string }) {
  if (runs.length === 0) return <p className="px-5 py-4 text-sm text-ink-3">This plan option has no production runs.</p>
  const { days, rows } = buildGantt(runs, lines.map((line) => line.line_id), firstDay)
  const byId = new Map(lines.map((line) => [line.line_id, line]))
  const items = [...new Set(runs.map((run) => run.item_id))].sort()
  const families = [...new Set(items.map(itemFamily))]
  const weekend = (day: string) => ['Sat', 'Sun'].includes(weekday(day))
  const columnTint = (day: string) => (day === firstDay ? 'bg-accent-soft/50' : weekend(day) ? 'bg-canvas' : '')

  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-0 text-xs">
          <thead>
            <tr>
              <th className="sticky left-0 z-10 w-32 border-r border-b border-line bg-surface px-5 py-2 text-left align-bottom font-medium text-ink-3">Line</th>
              {days.map((day) => (
                <th
                  key={day}
                  className={`min-w-36 border-b px-2 py-2 text-left font-normal whitespace-nowrap ${day === firstDay ? 'border-b-accent bg-accent-soft text-accent' : `border-line ${weekend(day) ? 'bg-canvas' : 'bg-surface'} text-ink-2`}`}
                  style={day === firstDay ? { borderBottomWidth: 2 } : undefined}
                >
                  <span className="block leading-4 opacity-75">{weekday(day)}</span>
                  <span className="block font-mono text-[13px] leading-5">{shortDay(day)}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const line = byId.get(row.lineId)
              return (
                <tr key={row.lineId}>
                  <th scope="row" className="sticky left-0 z-10 border-r border-b border-line bg-surface px-5 py-2 text-left font-normal whitespace-nowrap">
                    <span className="flex items-center gap-2.5">
                      <Lamp availableSec={line?.available_sec} />
                      <span className="font-mono text-[13px] text-ink">{row.lineId}</span>
                      <span className="text-ink-3">{line?.stage}</span>
                    </span>
                  </th>
                  {days.map((day) => (
                    <td key={day} className={`h-12 border-b border-line p-1.5 align-top ${columnTint(day)}`}>
                      <div className="space-y-1">
                        {(row.cells[day] ?? []).map((run, i) => (
                          <Block key={i} run={run} />
                        ))}
                      </div>
                    </td>
                  ))}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 px-5 py-3 text-xs text-ink-2">
        {families.map((family) => (
          <span key={family} className="flex items-center gap-1.5">
            <span className="mr-0.5 text-ink-3">{family}</span>
            {items
              .filter((item) => itemFamily(item) === family)
              .map((item) => {
                const swatch = itemColor(item)
                return (
                  <span key={item} className="inline-flex h-5 items-center rounded-md border px-1.5 font-mono" style={{ background: swatch.background, borderColor: swatch.border, color: swatch.text }}>
                    {item.replace(/^TV\d{2}_/, '')}
                  </span>
                )
              })}
          </span>
        ))}
        <span className="ml-auto flex items-center gap-1.5">
          <span className="relative inline-flex h-5 w-5 overflow-hidden rounded-md border border-line-strong text-ink-3">
            <span className="absolute inset-y-0 left-0 w-1.5 opacity-60" style={HATCH} />
          </span>
          Changeover before the run
        </span>
      </div>
    </div>
  )
}
