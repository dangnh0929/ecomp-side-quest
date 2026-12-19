import { RunBar } from '../components/RunBar'
import { Badge, Notice, Panel } from '../components/ui'
import { deltaTone, KPI_ROWS, money } from '../lib/format'
import type { RunState } from '../lib/run'
import { whatIfCount } from '../lib/whatIf'

const PARTS = [
  { key: 'changeover_cost', label: 'Changeover', lead: 'bg-accent', quiet: 'bg-ink/55' },
  { key: 'late_penalty_cost', label: 'Late penalty', lead: 'bg-accent/55', quiet: 'bg-ink/30' },
  { key: 'holding_cost', label: 'Holding', lead: 'bg-accent/25', quiet: 'bg-ink/15' },
] as const

export function Report({ runs, whatIfs, onRun }: { runs: RunState; whatIfs: number; onRun: (() => void) | null }) {
  const run = runs.latest
  if (!run) return <RunBar runs={runs} whatIfs={whatIfs} onRun={onRun} />

  const { options, currency, recommended_option_id } = run.result
  const baseline = options.find((option) => option.is_baseline)
  const scale = Math.max(1, ...options.map((option) => option.kpis.total_cost))
  const share = (value: number) => `${(value / scale) * 100}%`
  const cell = 'h-11 px-3 text-right tabular-nums whitespace-nowrap last:pr-5'
  const tint = (id: string) => (id === recommended_option_id ? 'bg-accent-soft/40' : '')

  return (
    <div className="space-y-6">
      <RunBar runs={runs} whatIfs={whatIfs} onRun={onRun} />
      {!baseline && (
        <Notice tone="info" title="No baseline plan in this result">
          Savings appear once the engine also returns the legacy SAP plan as an option marked <code className="font-mono">is_baseline</code>.
        </Notice>
      )}

      <Panel
        title="Total cost by option"
        subtitle="Each bar splits the plan's cost into changeover, late penalty and holding"
        actions={
          <span className="flex items-center gap-4 text-xs text-ink-2">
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
          </span>
        }
      >
        <div className="space-y-3 pt-2">
          {options.map((option) => {
            const lead = option.option_id === recommended_option_id
            return (
              <div key={option.option_id} className="grid grid-cols-[300px_minmax(0,1fr)_140px] items-center gap-4">
                <div className="flex min-w-0 items-center gap-2">
                  <span className={`truncate text-sm ${lead ? 'font-medium text-ink' : 'text-ink-2'}`}>{option.label}</span>
                  {lead && <Badge tone="accent">Recommended</Badge>}
                </div>
                <div className="relative h-7">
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
      </Panel>

      <Panel
        flush
        title="Cost comparison"
        subtitle={`Plan for ${run.request.current_day} with ${whatIfCount(run.request)} what-if overrides. Solved in ${run.result.solver_runtime_sec.toFixed(1)} s.`}
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-line bg-canvas/60 text-xs text-ink-3">
                <th className="h-9 px-3 pl-5 font-medium">KPI</th>
                {options.map((option) => (
                  <th key={option.option_id} className={`px-3 py-2 text-right font-medium last:pr-5 ${tint(option.option_id)}`}>
                    <div className="flex flex-col items-end gap-1">
                      <span className="text-ink">{option.label}</span>
                      <span className="flex gap-1">
                        {option.option_id === recommended_option_id && <Badge tone="accent">Recommended</Badge>}
                        {option.is_baseline && <Badge>Baseline</Badge>}
                      </span>
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {KPI_ROWS.map((row) => (
                <tr key={row.key}>
                  <td className="h-11 px-3 pl-5 whitespace-nowrap">{row.label}</td>
                  {options.map((option) => (
                    <td key={option.option_id} className={`${cell} ${tint(option.option_id)}`}>
                      {row.format(option.kpis[row.key], currency)}
                    </td>
                  ))}
                </tr>
              ))}
              {baseline && (
                <tr className="font-medium">
                  <td className="h-11 px-3 pl-5 whitespace-nowrap">Saving against the baseline</td>
                  {options.map((option) => {
                    const saving = baseline.kpis.total_cost - option.kpis.total_cost
                    return (
                      <td key={option.option_id} className={`${cell} ${tint(option.option_id)} ${option.is_baseline ? 'text-ink-3' : deltaTone(KPI_ROWS[0], -saving)}`}>
                        {option.is_baseline ? '—' : money(saving, currency)}
                      </td>
                    )
                  })}
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title="Why the AI recommends this plan">
        <p className="text-sm whitespace-pre-line text-ink-2">{run.result.explanation_text}</p>
      </Panel>
    </div>
  )
}
