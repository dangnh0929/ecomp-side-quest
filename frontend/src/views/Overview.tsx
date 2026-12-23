import { ArrowRight } from 'lucide-react'
import { useState } from 'react'
import type { DailySummary, InboundPo } from '../api/client'
import { CostBars } from '../components/CostBars'
import { Timeline } from '../components/Timeline'
import { Badge, Code, DataTable, ItemChip, Panel, StatStrip, Sub, type Column, type StatItem } from '../components/ui'
import { daysBetween, shortDay } from '../lib/dates'
import { deltaTone, formatDelta, int, KPI_ROWS, money, signedDays } from '../lib/format'
import { lateOrders, recommended, type RunState } from '../lib/run'

const ROWS = 5
const SIX_WEEKS = 42
const PENALTY = KPI_ROWS.find((row) => row.key === 'late_penalty_cost')!

function More({ href, children }: { href: string; children: string }) {
  return (
    <a href={href} className="group flex h-7 items-center gap-1 rounded-md text-[13px] font-medium whitespace-nowrap text-accent transition-colors duration-150 hover:text-accent-hover">
      {children}
      <ArrowRight size={16} strokeWidth={1.5} className="transition-transform duration-150 group-hover:translate-x-0.5" aria-hidden />
    </a>
  )
}

export function Overview({ summary, runs }: { summary: DailySummary; runs: RunState }) {
  const [wholePlan, setWholePlan] = useState(false)
  const latePos = summary.inbound_pos.filter((po) => po.delay_days > 0).sort((a, b) => b.delay_days - a.delay_days)
  const units = summary.orders.reduce((total, order) => total + order.qty, 0)
  const orders = new Map(summary.orders.map((order) => [order.order_id, order]))
  const daysLeft = summary.horizon_days - daysBetween(summary.planning_start_date, summary.current_day)

  const run = runs.latest
  const plan = run && recommended(run)
  const baseline = run?.result.options.find((option) => option.is_baseline)
  const late = plan ? lateOrders(plan) : []
  const saving = plan && baseline ? baseline.kpis.total_cost - plan.kpis.total_cost : 0

  const penaltyStat = (): Partial<StatItem> => {
    if (!run || !plan) return { value: '—', note: 'known after a run' }
    const value = money(plan.kpis.late_penalty_cost, run.result.currency)
    if (!baseline) return { value }
    const delta = plan.kpis.late_penalty_cost - baseline.kpis.late_penalty_cost
    return { value, note: `${formatDelta(PENALTY, delta, run.result.currency)} vs baseline`, noteTone: deltaTone(PENALTY, delta) }
  }

  const poColumns: Column<InboundPo>[] = [
    {
      header: 'PO',
      cell: (po) => (
        <>
          <Code>{po.po_id}</Code>
          <Sub>{po.material_id}</Sub>
        </>
      ),
    },
    { header: 'Qty', numeric: true, cell: (po) => int(po.qty) },
    {
      header: 'Latest ETA',
      cell: (po) => (
        <>
          <Code>{shortDay(po.eta_day)}</Code>
          <Sub>planned {shortDay(po.planned_arrival_day)}</Sub>
        </>
      ),
    },
    { header: 'Delay', numeric: true, cell: (po) => <span className="font-mono text-[13px] font-medium text-bad">{signedDays(po.delay_days)}</span> },
    { header: 'Orders using it', numeric: true, cell: (po) => int(summary.orders.filter((order) => po.affected_fg_ids.includes(order.fg_id)).length) },
  ]

  const lateColumns: Column<(typeof late)[number]>[] = [
    {
      header: 'Order',
      cell: (o) => (
        <>
          <Code>{o.order_id}</Code>
          <Sub>{orders.get(o.order_id)?.customer_id ?? '—'}</Sub>
        </>
      ),
    },
    {
      header: 'FG item',
      cell: (o) => {
        const order = orders.get(o.order_id)
        return order ? <ItemChip id={order.fg_id} /> : '—'
      },
    },
    {
      header: 'Ready-by',
      cell: (o) => {
        const order = orders.get(o.order_id)
        return <Code>{order ? shortDay(order.ready_by_day) : '—'}</Code>
      },
    },
    { header: 'Completion', cell: (o) => (o.completion_day ? <Code>{shortDay(o.completion_day)}</Code> : '—') },
    {
      header: 'Days late',
      numeric: true,
      cell: (o) => (o.completion_day ? <span className="font-mono text-[13px] font-medium text-bad">{signedDays(o.days_late)}</span> : <Badge tone="bad">not planned</Badge>),
    },
  ]

  return (
    <div className="space-y-6">
      <StatStrip
        items={[
          { label: 'Orders received', value: int(summary.orders.length), note: `${int(units)} TVs` },
          {
            label: 'Late POs',
            value: int(latePos.length),
            note: latePos.length ? `worst delay ${signedDays(latePos[0].delay_days)}` : 'no inbound PO is late',
            tone: latePos.length ? 'warn' : 'neutral',
          },
          {
            label: 'Late orders',
            value: plan ? int(late.length) : '—',
            note: plan ? (baseline ? `${lateOrders(baseline).length} in the baseline plan` : `of ${plan.orders.length} orders`) : 'known after a run',
            tone: late.length ? 'bad' : 'neutral',
          },
          { label: 'Late penalty', value: '—', ...penaltyStat() },
        ]}
      />

      <Panel
        flush
        title="Production schedule"
        subtitle={plan ? `Recommended plan: ${plan.label}` : 'Late material arrivals ahead. Run AI reschedule to fill the lines.'}
        actions={
          <>
            <div role="group" aria-label="Schedule range" className="flex rounded-lg border border-line bg-canvas p-0.5">
              {[false, true].map((whole) => (
                <button
                  key={String(whole)}
                  type="button"
                  aria-pressed={wholePlan === whole}
                  onClick={() => setWholePlan(whole)}
                  className={`h-7 rounded-md px-2.5 text-[13px] transition-colors duration-150 ${wholePlan === whole ? 'bg-surface font-medium text-ink shadow-[0_0_0_1px_var(--color-line)]' : 'text-ink-2 hover:text-ink'}`}
                >
                  {whole ? 'Whole plan' : '6 weeks'}
                </button>
              ))}
            </div>
            <span className="ml-2 hidden sm:block">
              <More href="#/schedule">Open Gantt</More>
            </span>
          </>
        }
      >
        <Timeline runs={plan?.runs ?? []} lines={summary.lines} latePos={latePos} currentDay={summary.current_day} days={wholePlan ? daysLeft : Math.min(SIX_WEEKS, daysLeft)} />
      </Panel>

      <div className="grid gap-6 xl:grid-cols-2">
        <Panel flush title="Material delays" subtitle="Longest delay first" actions={latePos.length > 0 && <More href="#/feed">{`All ${latePos.length} late POs`}</More>}>
          <DataTable rows={latePos.slice(0, ROWS)} columns={poColumns} rowKey={(po) => po.po_id} empty="No inbound PO is late." />
        </Panel>
        <Panel
          flush
          title="Late orders"
          subtitle="Past their ready-by day in the recommended plan"
          actions={late.length > ROWS && <More href="#/schedule">{`All ${late.length} late orders`}</More>}
        >
          <DataTable rows={late.slice(0, ROWS)} columns={lateColumns} rowKey={(o) => o.order_id} empty={plan ? 'Every order finishes by its ready-by day.' : 'Run AI reschedule to see which orders finish late.'} />
        </Panel>
      </div>

      {run && (
        <Panel title="Cost by plan option" actions={<More href="#/report">Compare costs</More>}>
          {baseline && (
            <p className="mb-5 flex flex-wrap items-baseline gap-x-2">
              <span className={`text-[28px] leading-8 font-medium tabular-nums ${deltaTone(KPI_ROWS[0], -saving)}`}>{money(Math.abs(saving), run.result.currency)}</span>
              <span className="text-sm text-ink-2">{saving >= 0 ? 'saved' : 'more'} by the recommended plan against the baseline</span>
            </p>
          )}
          <CostBars run={run} />
        </Panel>
      )}
    </div>
  )
}
