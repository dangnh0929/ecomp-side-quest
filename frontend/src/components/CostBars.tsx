import { money } from '../lib/format'
import type { Run } from '../lib/run'
import { Badge } from './ui'

const PARTS = [
  { key: 'changeover_cost', label: 'Changeover', lead: 'bg-accent', quiet: 'bg-ink/55' },
  { key: 'late_penalty_cost', label: 'Late penalty', lead: 'bg-accent/55', quiet: 'bg-ink/30' },
  { key: 'holding_cost', label: 'Holding', lead: 'bg-accent/25', quiet: 'bg-ink/15' },
] as const

export function CostBars({ run }: { run: Run }) {
  const { options, currency, recommended_option_id } = run.result
  const baseline = options.find((option) => option.is_baseline)
  const scale = Math.max(1, ...options.map((option) => option.kpis.total_cost))
  const share = (value: number) => `${(value / scale) * 100}%`

  return (
    <div>
      <div className="space-y-3">
        {options.map((option) => {
          const lead = option.option_id === recommended_option_id
          return (
            <div key={option.option_id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 md:grid-cols-[248px_minmax(0,1fr)_128px]">
              <div className="flex min-w-0 items-center gap-2">
                <span className={`truncate text-sm ${lead ? 'font-medium text-ink' : 'text-ink-2'}`}>{option.label}</span>
                {lead && <Badge tone="accent">Recommended</Badge>}
                {option.is_baseline && <Badge>Baseline</Badge>}
              </div>
              <div className="relative order-last col-span-2 h-7 md:order-none md:col-span-1">
                <div className="flex h-full overflow-hidden rounded-md bg-canvas">
                  {PARTS.map((part) => (
                    <div
                      key={part.key}
                      title={`${part.label}: ${money(option.kpis[part.key], currency)}`}
                      className={`h-full ${lead ? part.lead : part.quiet}`}
                      style={{ width: share(option.kpis[part.key]) }}
                    />
                  ))}
                </div>
                {baseline && <div className="absolute -inset-y-1 border-l border-dashed border-ink" style={{ left: share(baseline.kpis.total_cost) }} />}
              </div>
              <span className={`text-right font-mono text-[13px] tabular-nums ${lead ? 'font-medium' : 'text-ink-2'}`}>{money(option.kpis.total_cost, currency)}</span>
            </div>
          )
        })}
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-2">
        {PARTS.map((part) => (
          <span key={part.key} className="flex items-center gap-1.5">
            <span className={`size-2 rounded-sm ${part.quiet}`} />
            {part.label}
          </span>
        ))}
        {baseline && (
          <span className="flex items-center gap-1.5">
            <span className="h-3 border-l border-dashed border-ink" />
            Baseline total
          </span>
        )}
      </div>
    </div>
  )
}
