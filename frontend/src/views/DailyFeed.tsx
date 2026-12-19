import { ChevronDown } from 'lucide-react'
import type { DailySummary, InboundPo, LineView, OrderView } from '../api/client'
import { Badge, Code, DataTable, ItemChip, Lamp, Panel, StatStrip, Sub, type Column } from '../components/ui'
import { daysBetween } from '../lib/dates'
import { hours, int, signedDays } from '../lib/format'
import { label } from '../lib/labels'

const PO_COLUMNS: Column<InboundPo>[] = [
  {
    header: 'PO',
    cell: (po) => (
      <>
        <Code>{po.po_id}</Code>
        <Sub>
          {po.material_id} · {po.supplier_id}
        </Sub>
      </>
    ),
  },
  { header: 'Qty', numeric: true, cell: (po) => int(po.qty) },
  {
    header: 'Latest ETA',
    cell: (po) => (
      <>
        <Code>{po.eta_day}</Code>
        <Sub>planned {po.planned_arrival_day}</Sub>
      </>
    ),
  },
  {
    header: 'Delay',
    numeric: true,
    cell: (po) => <span className={`font-mono text-[13px] ${po.delay_days > 0 ? 'font-medium text-bad' : 'text-ink-3'}`}>{signedDays(po.delay_days)}</span>,
  },
  {
    header: 'Reason',
    cell: (po) => (
      <>
        <span title={po.eta_reason ?? undefined}>{label(po.eta_reason)}</span>
        <Sub>{po.eta_reported_day ? `reported ${po.eta_reported_day}` : 'no ETA update'}</Sub>
      </>
    ),
  },
  {
    header: 'Affected FG items',
    cell: (po) => (
      <div className="flex max-w-64 flex-wrap gap-1">
        {po.affected_fg_ids.map((id) => (
          <ItemChip key={id} id={id} />
        ))}
      </div>
    ),
  },
  { header: 'Status', cell: (po) => <span title={po.status} className="text-ink-2">{label(po.status)}</span> },
]

function orderColumns(currentDay: string): Column<OrderView>[] {
  return [
    {
      header: 'Order',
      cell: (o) => (
        <>
          <Code>{o.order_id}</Code>
          <Sub>ordered {o.order_day}</Sub>
        </>
      ),
    },
    {
      header: 'Customer',
      cell: (o) => (
        <>
          <Code>{o.customer_id}</Code>
          <Sub>
            <span title={o.segment ?? undefined}>{label(o.segment)}</span>
          </Sub>
        </>
      ),
    },
    { header: 'FG item', cell: (o) => <ItemChip id={o.fg_id} /> },
    { header: 'Qty', numeric: true, cell: (o) => int(o.qty) },
    { header: 'Ready-by', cell: (o) => <Code>{o.ready_by_day}</Code> },
    {
      header: 'Days left',
      numeric: true,
      cell: (o) => {
        const left = daysBetween(currentDay, o.ready_by_day)
        if (left < 0) return <Badge tone="bad">{-left} d overdue</Badge>
        return <span className={left <= 7 ? 'font-medium text-warn' : ''}>{left}</span>
      },
    },
    {
      header: 'ETD',
      cell: (o) => (
        <>
          <Code>{o.etd_day}</Code>
          <Sub>
            test {o.pre_ship_test_days ?? '—'} d · customs {o.customs_days ?? '—'} d
          </Sub>
        </>
      ),
    },
    { header: 'Penalty', numeric: true, cell: (o) => o.penalty_usd_unit_day ?? '—' },
    { header: 'Shipments', numeric: true, cell: (o) => o.shipment_count },
    { header: 'Priority', numeric: true, cell: (o) => o.priority_class },
  ]
}

const DAY_SEC = 24 * 3600

function LineRow({ line }: { line: LineView }) {
  const sec = line.available_sec
  return (
    <li className="-mt-px -ml-px border-t border-l border-line px-5 py-4">
      <div className="flex items-center gap-2.5">
        <Lamp availableSec={sec} />
        <Code>{line.line_id}</Code>
        <span className="text-xs text-ink-3">{line.stage}</span>
        <span className="ml-auto font-mono text-[13px] tabular-nums">{sec === 0 ? <span className="text-bad">Down</span> : hours(sec)}</span>
      </div>
      <div className="mt-2 ml-[18px] h-1 rounded-full bg-raised">
        <div className="h-full rounded-full bg-ink/60" style={{ width: `${Math.min(1, (sec ?? 0) / DAY_SEC) * 100}%` }} />
      </div>
      <p className="mt-1.5 ml-[18px] text-xs text-ink-3">
        {line.shifts} shifts · {line.headcount} crew · {line.changeover_min} min changeover
      </p>
    </li>
  )
}

export function DailyFeed({ summary }: { summary: DailySummary }) {
  const alerts = summary.inbound_pos.filter((po) => po.delay_days > 0)
  const units = summary.orders.reduce((total, order) => total + order.qty, 0)
  const worst = Math.max(0, ...alerts.map((po) => po.delay_days))
  const running = summary.lines.filter((line) => (line.available_sec ?? 0) > 0)
  const capacity = running.reduce((total, line) => total + (line.available_sec ?? 0), 0)

  return (
    <div className="space-y-6">
      <StatStrip
        items={[
          { label: 'Orders received', value: int(summary.orders.length), note: `${int(units)} TVs` },
          { label: 'Not yet received', value: int(summary.orders_not_yet_received), note: 'orders dated after the current day' },
          {
            label: 'Delay alerts',
            value: int(alerts.length),
            note: alerts.length ? `worst delay ${signedDays(worst)}` : 'no inbound PO is late',
            tone: alerts.length ? 'warn' : 'neutral',
          },
          { label: 'Lines running today', value: `${running.length} / ${summary.lines.length}`, note: `${hours(capacity)} of line time` },
        ]}
      />

      <Panel
        flush
        title="Material delay alerts"
        subtitle="Inbound POs whose latest ETA, as reported by the current day, is later than planned"
        actions={<span className="font-mono text-xs text-ink-3">{alerts.length} of {summary.inbound_pos.length} POs</span>}
      >
        <DataTable rows={alerts} columns={PO_COLUMNS} rowKey={(po) => po.po_id} empty="No inbound PO is late." />
      </Panel>

      <Panel
        flush
        title="Orders received"
        subtitle="Most urgent first. Ready-by is the ETD minus the customer's pre-ship test and customs days. Penalty is in USD per unit per day late."
      >
        <DataTable rows={summary.orders} columns={orderColumns(summary.current_day)} rowKey={(o) => o.order_id} empty="No orders received yet." />
      </Panel>

      <Panel flush title="Lines today" subtitle="Available hours out of 24, from the line calendar">
        {summary.lines.length === 0 ? (
          <p className="px-5 py-4 text-sm text-ink-3">The scenario lists no lines.</p>
        ) : (
          <ul className="grid overflow-hidden rounded-b-xl sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
            {summary.lines.map((line) => (
              <LineRow key={line.line_id} line={line} />
            ))}
          </ul>
        )}
      </Panel>

      <details className="group rounded-xl border border-line bg-surface">
        <summary className="flex h-14 cursor-pointer list-none items-center gap-2.5 rounded-xl px-5 text-[15px] font-medium transition-colors duration-150 hover:bg-canvas [&::-webkit-details-marker]:hidden">
          <ChevronDown size={16} strokeWidth={1.5} className="-rotate-90 text-ink-3 transition-transform duration-200 group-open:rotate-0" aria-hidden />
          All inbound POs
          <span className="ml-auto font-mono text-xs font-normal text-ink-3">{summary.inbound_pos.length}</span>
        </summary>
        <div className="border-t border-line">
          <DataTable rows={summary.inbound_pos} columns={PO_COLUMNS} rowKey={(po) => po.po_id} empty="No PO arrives on or after the current day." />
        </div>
      </details>
    </div>
  )
}
