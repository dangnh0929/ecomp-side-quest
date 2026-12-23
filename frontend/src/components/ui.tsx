import { Info, TriangleAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import type { DatasetIssue } from '../api/client'
import { itemColor } from '../lib/items'

export function Panel({ title, subtitle, actions, flush = false, className = '', children }: { title: string; subtitle?: string; actions?: ReactNode; flush?: boolean; className?: string; children: ReactNode }) {
  return (
    <section className={`flex min-w-0 flex-col rounded-xl border border-line bg-surface ${className}`}>
      <header className="flex items-start justify-between gap-4 px-5 pt-4 pb-3">
        <div className="min-w-0">
          <h2 className="text-[15px] leading-6 font-medium">{title}</h2>
          {subtitle && <p className="text-[13px] leading-5 text-ink-2">{subtitle}</p>}
        </div>
        {actions && <div className="flex shrink-0 items-center gap-2 pt-0.5">{actions}</div>}
      </header>
      <div className={`flex-1 ${flush ? 'border-t border-line' : 'px-5 pb-5'}`}>{children}</div>
    </section>
  )
}

const STAT_TONES = { neutral: 'text-ink', warn: 'text-warn', bad: 'text-bad', good: 'text-good' }

export interface StatItem {
  label: string
  value: ReactNode
  note?: ReactNode
  tone?: keyof typeof STAT_TONES
  noteTone?: string
}

export function StatStrip({ items }: { items: StatItem[] }) {
  return (
    <div className={`grid grid-cols-2 overflow-hidden rounded-xl border border-line bg-surface ${items.length > 4 ? 'lg:grid-cols-3 2xl:grid-cols-6' : 'lg:grid-cols-4'}`}>
      {items.map((item) => (
        <div key={item.label} className="-mt-px -ml-px border-t border-l border-line px-5 py-4">
          <p className="text-[13px] leading-5 text-ink-2">{item.label}</p>
          <p className={`mt-1 text-[28px] leading-8 font-medium tabular-nums ${STAT_TONES[item.tone ?? 'neutral']}`}>{item.value}</p>
          <p className={`mt-1 min-h-4 text-xs leading-4 ${item.noteTone ?? 'text-ink-3'}`}>{item.note}</p>
        </div>
      ))}
    </div>
  )
}

const NOTICE_TONES = {
  info: { box: 'border-line bg-surface', icon: 'text-accent', Icon: Info },
  error: { box: 'border-bad/20 bg-bad-soft', icon: 'text-bad', Icon: TriangleAlert },
}

export function Notice({ tone, title, children, issues = [], icon }: { tone: keyof typeof NOTICE_TONES; title: string; children?: ReactNode; issues?: DatasetIssue[]; icon?: ReactNode }) {
  const style = NOTICE_TONES[tone]
  return (
    <div role={tone === 'error' ? 'alert' : 'status'} className={`flex gap-3 rounded-xl border px-5 py-4 text-sm ${style.box}`}>
      <span className={`mt-0.5 shrink-0 ${style.icon}`}>{icon ?? <style.Icon size={18} strokeWidth={1.5} aria-hidden />}</span>
      <div className="min-w-0">
        <p className="font-medium">{title}</p>
        {children && <div className="mt-1 whitespace-pre-line text-ink-2">{children}</div>}
        {issues.length > 0 && (
          <ul className="mt-3 space-y-1 font-mono text-xs text-ink">
            {issues.map((issue, i) => (
              <li key={i}>
                {[issue.file, issue.sheet, issue.row && `row ${issue.row}`, issue.column].filter(Boolean).join(' / ')}: {issue.message}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

const BADGE_TONES = {
  neutral: 'bg-raised text-ink-2',
  accent: 'bg-accent-soft text-accent',
  bad: 'bg-bad-soft text-bad',
}

export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: keyof typeof BADGE_TONES }) {
  return <span className={`inline-flex h-5 items-center rounded-md px-1.5 text-xs font-medium whitespace-nowrap ${BADGE_TONES[tone]}`}>{children}</span>
}

export function Lamp({ availableSec }: { availableSec: number | null | undefined }) {
  const [color, state] = availableSec == null ? ['bg-ink-3/40', 'no calendar'] : availableSec > 0 ? ['bg-good', 'running'] : ['bg-bad', 'down']
  return <span title={`Line ${state} today`} className={`inline-block size-2 shrink-0 rounded-full ring-2 ring-white ${color}`} />
}

export const Code = ({ children }: { children: ReactNode }) => <span className="font-mono text-[13px]">{children}</span>

export const Sub = ({ children }: { children: ReactNode }) => <span className="block text-xs leading-4 text-ink-3">{children}</span>

export function ItemChip({ id }: { id: string }) {
  const swatch = itemColor(id)
  return (
    <span
      className="inline-flex h-5 items-center rounded-md border px-1.5 font-mono text-xs whitespace-nowrap"
      style={{ background: swatch.background, borderColor: swatch.border, color: swatch.text }}
    >
      {id}
    </span>
  )
}

export interface Column<T> {
  header: string
  cell: (row: T) => ReactNode
  numeric?: boolean
}

export function DataTable<T>({ rows, columns, rowKey, empty }: { rows: T[]; columns: Column<T>[]; rowKey: (row: T) => string; empty: string }) {
  if (rows.length === 0) return <p className="px-5 py-4 text-sm text-ink-3">{empty}</p>
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-line bg-canvas/60 text-xs text-ink-3">
            {columns.map((column) => (
              <th key={column.header} className={`h-9 px-3 font-medium whitespace-nowrap first:pl-5 last:pr-5 ${column.numeric ? 'text-right' : ''}`}>
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((row) => (
            <tr key={rowKey(row)} className="transition-colors duration-150 hover:bg-canvas">
              {columns.map((column) => (
                <td key={column.header} className={`h-11 px-3 py-2 whitespace-nowrap first:pl-5 last:pr-5 ${column.numeric ? 'text-right tabular-nums' : ''}`}>
                  {column.cell(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
