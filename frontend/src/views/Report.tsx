import { CostBars } from '../components/CostBars'
import { NoPlan } from '../components/Run'
import { Badge, Notice, Panel } from '../components/ui'
import { deltaTone, KPI_ROWS, money } from '../lib/format'
import type { RunState } from '../lib/run'
import { whatIfCount } from '../lib/whatIf'

export function Report({ runs, currentDay }: { runs: RunState; currentDay: string }) {
  const run = runs.latest
  if (!run) return <NoPlan day={currentDay}>Run AI reschedule to compare the cost of each plan option.</NoPlan>

  const { options, currency, recommended_option_id } = run.result
  const baseline = options.find((option) => option.is_baseline)
  const cell = 'h-11 px-3 text-right tabular-nums whitespace-nowrap last:pr-5'
  const tint = (id: string) => (id === recommended_option_id ? 'bg-accent-soft/40' : '')

  return (
    <div className="space-y-6">
      {!baseline && (
        <Notice tone="info" title="No baseline plan in this result">
          Savings appear once the engine also returns the legacy SAP plan as an option marked <code className="font-mono">is_baseline</code>.
        </Notice>
      )}

      <Panel title="Total cost by option" subtitle="Each bar splits the plan's cost into changeover, late penalty and holding">
        <CostBars run={run} />
      </Panel>

      <Panel
        flush
        title="Cost breakdown"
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
