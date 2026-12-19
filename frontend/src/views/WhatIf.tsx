import { X } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import type { DailySummary } from '../api/client'
import { RunBar } from '../components/RunBar'
import { INPUT, SECONDARY } from '../components/styles'
import { DataTable, Panel, type Column } from '../components/ui'
import { deltaTone, formatDelta, KPI_ROWS, type KpiRow } from '../lib/format'
import { recommended, type RunState } from '../lib/run'
import { upsert, whatIfCount, type WhatIf as WhatIfs } from '../lib/whatIf'

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block text-xs text-ink-2">
      {label}
      {children}
    </label>
  )
}

function Overrides({ items, onRemove }: { items: { key: string; text: string }[]; onRemove: (key: string) => void }) {
  if (items.length === 0) return null
  return (
    <ul className="mt-4 space-y-1 border-t border-line pt-3">
      {items.map((item) => (
        <li key={item.key} className="flex h-8 items-center justify-between gap-2 rounded-md bg-canvas pr-1 pl-2.5 font-mono text-[13px]">
          <span className="truncate">{item.text}</span>
          <button
            type="button"
            onClick={() => onRemove(item.key)}
            aria-label={`Remove ${item.text}`}
            className="grid size-6 shrink-0 place-items-center rounded text-ink-3 transition-colors duration-150 hover:bg-raised hover:text-bad"
          >
            <X size={14} strokeWidth={1.5} aria-hidden />
          </button>
        </li>
      ))}
    </ul>
  )
}

export function WhatIf({ summary, whatIf, onChange, runs, onRun }: { summary: DailySummary; whatIf: WhatIfs; onChange: (whatIf: WhatIfs) => void; runs: RunState; onRun: (() => void) | null }) {
  const [delay, setDelay] = useState({ po: '', eta: '' })
  const [extension, setExtension] = useState({ order: '', days: '1' })
  const [weight, setWeight] = useState({ order: '', multiplier: '2' })

  const pos = new Map(summary.inbound_pos.map((po) => [po.po_id, po]))
  const orders = new Map(summary.orders.map((order) => [order.order_id, order]))
  const delayPo = pos.has(delay.po) ? delay.po : ''
  const extensionOrder = orders.has(extension.order) ? extension.order : ''
  const weightOrder = orders.has(weight.order) ? weight.order : ''
  const extraDays = Number(extension.days)
  const multiplier = Number(weight.multiplier)

  const submit = (event: FormEvent, next: WhatIfs) => {
    event.preventDefault()
    onChange(next)
  }

  const orderOptions = summary.orders.map((order) => (
    <option key={order.order_id} value={order.order_id}>
      {order.order_id} · {order.customer_id} · {order.fg_id} · ready-by {order.ready_by_day}
    </option>
  ))

  const latest = runs.latest
  const previous = runs.previous

  const comparison: Column<KpiRow>[] = latest
    ? [
        { header: 'KPI', cell: (row) => row.label },
        ...(previous ? [{ header: 'Previous run', numeric: true, cell: (row: KpiRow) => row.format(recommended(previous).kpis[row.key], previous.result.currency) }] : []),
        { header: 'This run', numeric: true, cell: (row) => <span className="font-medium">{row.format(recommended(latest).kpis[row.key], latest.result.currency)}</span> },
        ...(previous
          ? [
              {
                header: 'Change',
                numeric: true,
                cell: (row: KpiRow) => {
                  const delta = recommended(latest).kpis[row.key] - recommended(previous).kpis[row.key]
                  return <span className={deltaTone(row, delta)}>{formatDelta(row, delta, latest.result.currency)}</span>
                },
              },
            ]
          : []),
      ]
    : []

  return (
    <div className="space-y-6">
      <div className="grid gap-6 xl:grid-cols-3">
        <Panel title="Material delay" subtitle="Move an inbound PO to a new arrival day">
          <form
            className="space-y-4"
            onSubmit={(e) => submit(e, { ...whatIf, delay_overrides: upsert(whatIf.delay_overrides, { po_id: delayPo, new_eta_day: delay.eta }, 'po_id') })}
          >
            <Field label="Purchase order">
              <select className={INPUT} value={delayPo} onChange={(e) => setDelay({ ...delay, po: e.target.value })}>
                <option value="">Choose a PO…</option>
                {summary.inbound_pos.map((po) => (
                  <option key={po.po_id} value={po.po_id}>
                    {po.po_id} · {po.material_id} · ETA {po.eta_day}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="New arrival day">
              <input type="date" className={`${INPUT} font-mono text-[13px]`} min={summary.current_day} value={delay.eta} onChange={(e) => setDelay({ ...delay, eta: e.target.value })} />
            </Field>
            <button type="submit" className={SECONDARY} disabled={!delayPo || !delay.eta || delay.eta < summary.current_day}>
              Add delay
            </button>
          </form>
          <Overrides
            items={whatIf.delay_overrides.map((o) => ({ key: o.po_id, text: `${o.po_id} arrives ${o.new_eta_day} (latest ETA ${pos.get(o.po_id)?.eta_day})` }))}
            onRemove={(key) => onChange({ ...whatIf, delay_overrides: whatIf.delay_overrides.filter((o) => o.po_id !== key) })}
          />
        </Panel>

        <Panel title="Deadline negotiation" subtitle="Give an order extra days before its ready-by day">
          <form
            className="space-y-4"
            onSubmit={(e) =>
              submit(e, { ...whatIf, deadline_extensions: upsert(whatIf.deadline_extensions, { order_id: extensionOrder, extra_days: extraDays }, 'order_id') })
            }
          >
            <Field label="Order">
              <select className={INPUT} value={extensionOrder} onChange={(e) => setExtension({ ...extension, order: e.target.value })}>
                <option value="">Choose an order…</option>
                {orderOptions}
              </select>
            </Field>
            <Field label="Extra days">
              <input type="number" min={1} step={1} className={`${INPUT} font-mono text-[13px]`} value={extension.days} onChange={(e) => setExtension({ ...extension, days: e.target.value })} />
            </Field>
            <button type="submit" className={SECONDARY} disabled={!extensionOrder || !Number.isInteger(extraDays) || extraDays < 1}>
              Add extension
            </button>
          </form>
          <Overrides
            items={whatIf.deadline_extensions.map((o) => ({ key: o.order_id, text: `${o.order_id} gets +${o.extra_days} d` }))}
            onRemove={(key) => onChange({ ...whatIf, deadline_extensions: whatIf.deadline_extensions.filter((o) => o.order_id !== key) })}
          />
        </Panel>

        <Panel title="Priority weight" subtitle="Make an order's late penalty count more or less">
          <form
            className="space-y-4"
            onSubmit={(e) => submit(e, { ...whatIf, weight_overrides: upsert(whatIf.weight_overrides, { order_id: weightOrder, multiplier }, 'order_id') })}
          >
            <Field label="Order">
              <select className={INPUT} value={weightOrder} onChange={(e) => setWeight({ ...weight, order: e.target.value })}>
                <option value="">Choose an order…</option>
                {orderOptions}
              </select>
            </Field>
            <Field label="Weight multiplier, above 1 counts more">
              <input type="number" min={0.1} step={0.1} className={`${INPUT} font-mono text-[13px]`} value={weight.multiplier} onChange={(e) => setWeight({ ...weight, multiplier: e.target.value })} />
            </Field>
            <button type="submit" className={SECONDARY} disabled={!weightOrder || !(multiplier > 0)}>
              Add weight
            </button>
          </form>
          <Overrides
            items={whatIf.weight_overrides.map((o) => ({ key: o.order_id, text: `${o.order_id} weight × ${o.multiplier}` }))}
            onRemove={(key) => onChange({ ...whatIf, weight_overrides: whatIf.weight_overrides.filter((o) => o.order_id !== key) })}
          />
        </Panel>
      </div>

      <RunBar runs={runs} whatIfs={whatIfCount(whatIf)} onRun={onRun} />

      {latest && (
        <Panel
          flush
          title="Recommended plan: this run against the previous run"
          subtitle={previous ? `Previous run had ${whatIfCount(previous.request)} what-if overrides; this run had ${whatIfCount(latest.request)}.` : 'Run again after changing the what-ifs to see the difference.'}
        >
          <DataTable rows={KPI_ROWS} columns={comparison} rowKey={(row) => row.key} empty="" />
          <div className="border-t border-line px-5 py-4">
            <p className="text-xs text-ink-3">Engine explanation</p>
            <p className="mt-1 text-sm whitespace-pre-line text-ink-2">{latest.result.explanation_text}</p>
          </div>
        </Panel>
      )}
    </div>
  )
}
