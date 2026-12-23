import { useState } from 'react'
import type { DailySummary, PlanOption } from '../api/client'
import { Gantt } from '../components/Gantt'
import { NoPlan } from '../components/Run'
import { Timeline } from '../components/Timeline'
import { Badge, Code, DataTable, Panel, StatStrip, type Column } from '../components/ui'
import { daysBetween } from '../lib/dates'
import { deltaTone, formatDelta, KPI_ROWS } from '../lib/format'
import { recommended, type RunState } from '../lib/run'

type Outcome = PlanOption['orders'][number]

export function Schedule({ summary, runs }: { summary: DailySummary; runs: RunState }) {
  const [selected, setSelected] = useState<string | null>(null)
  const run = runs.latest
  const option = run && (run.result.options.find((o) => o.option_id === selected) ?? recommended(run))
  const baseline = run?.result.options.find((o) => o.is_baseline)
  const latePos = summary.inbound_pos.filter((po) => po.delay_days > 0)
  const daysLeft = summary.horizon_days - daysBetween(summary.planning_start_date, summary.current_day)
  const readyBy = new Map(summary.orders.map((order) => [order.order_id, order.ready_by_day]))

  const outcomeColumns: Column<Outcome>[] = [
    { header: 'Order', cell: (o) => <Code>{o.order_id}</Code> },
    { header: 'Ready-by', cell: (o) => <Code>{readyBy.get(o.order_id) ?? '—'}</Code> },
    { header: 'Completion', cell: (o) => (o.completion_day ? <Code>{o.completion_day}</Code> : <Badge tone="bad">not planned</Badge>) },
    {
      header: 'Days late',
      numeric: true,
      cell: (o) => (o.days_late > 0 ? <Badge tone="bad">{o.days_late} d late</Badge> : <span className="text-ink-3">on time</span>),
    },
  ]

  return (
    <div className="space-y-6">
      {!run && <NoPlan day={summary.current_day}>Run AI reschedule to see each line&apos;s runs, day by day.</NoPlan>}
      {run && option && (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-sm text-ink-2">Plan option</span>
            <div role="tablist" aria-label="Plan options" className="inline-flex flex-wrap gap-1 rounded-[10px] border border-line bg-surface p-1">
              {run.result.options.map((o) => {
                const active = o.option_id === option.option_id
                return (
                  <button
                    key={o.option_id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => setSelected(o.option_id)}
                    className={`flex h-8 items-center gap-2 rounded-md px-3 text-sm transition-colors duration-150 ${active ? 'bg-raised font-medium text-ink shadow-[inset_0_0_0_1px_var(--color-line)]' : 'text-ink-2 hover:bg-canvas hover:text-ink'}`}
                  >
                    {o.label}
                    {o.option_id === run.result.recommended_option_id && <Badge tone="accent">Recommended</Badge>}
                    {o.is_baseline && <Badge>Baseline</Badge>}
                  </button>
                )
              })}
            </div>
          </div>

          <StatStrip
            items={KPI_ROWS.map((row) => {
              const value = option.kpis[row.key]
              const showDelta = baseline && !option.is_baseline
              const delta = showDelta ? value - baseline.kpis[row.key] : 0
              return {
                label: row.label,
                value: row.format(value, run.result.currency),
                note: showDelta ? `${formatDelta(row, delta, run.result.currency)} vs baseline` : option.is_baseline ? 'baseline plan' : undefined,
                noteTone: showDelta ? deltaTone(row, delta) : undefined,
              }
            })}
          />

          <Panel flush title="Whole plan" subtitle="Back-to-back runs of one item, joined into one bar. Hover a bar for its units and days.">
            <Timeline runs={option.runs} lines={summary.lines} latePos={latePos} currentDay={summary.current_day} days={daysLeft} />
          </Panel>

          <Panel flush title="Runs by day" subtitle="Production runs per line and day, in production order. Hover a run for its order.">
            <Gantt runs={option.runs} lines={summary.lines} firstDay={run.request.current_day} />
          </Panel>

          <Panel flush title="Order outcomes" subtitle="When each order finishes under this option, against its ready-by day">
            <DataTable rows={option.orders} columns={outcomeColumns} rowKey={(o) => o.order_id} empty="This option reports no order outcomes." />
          </Panel>
        </>
      )}
    </div>
  )
}
