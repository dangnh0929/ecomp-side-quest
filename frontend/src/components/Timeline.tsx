import type { InboundPo, LineView, ProductionRun } from '../api/client'
import { addDays, daysBetween, shortDay } from '../lib/dates'
import { int, signedDays } from '../lib/format'
import { itemColor } from '../lib/items'
import { buildCampaigns, mondaysIn, type Campaign } from '../lib/timeline'
import { ItemLegend } from './ItemLegend'
import { Lamp } from './ui'

const STAGES: Record<string, string> = { SF: 'Subassembly', FG: 'Final assembly' }
const ROW = 'grid grid-cols-[104px_minmax(0,1fr)]'

const campaignTitle = (campaign: Campaign, lineId: string) =>
  `${campaign.itemId} × ${int(campaign.qty)} on ${lineId}, ` +
  (campaign.firstDay === campaign.lastDay ? shortDay(campaign.firstDay) : `${shortDay(campaign.firstDay)} to ${shortDay(campaign.lastDay)}`)

const fits = (label: string, px: number) => px > label.length * 7.5 + 12

/** The plan at a glance: one bar per campaign, on the same days as the late POs it has to work around. */
export function Timeline({ runs, lines, latePos, currentDay, days }: { runs: ProductionRun[]; lines: LineView[]; latePos: InboundPo[]; currentDay: string; days: number }) {
  const from = addDays(currentDay, -1)
  const span = days + 1
  const at = (offset: number) => `${(offset / span) * 100}%`
  // Labels are placed for a 960 px track, the width at 1440 px.
  const px = (length: number) => (length / span) * 960
  const roomy = px(1) >= 20
  const campaigns = buildCampaigns(runs, from)
  const mondays = mondaysIn(from, span)
  const stages = [...new Set(lines.map((line) => line.stage))]
  const visible = runs.filter((run) => daysBetween(from, run.day) < span)
  const items = [...new Set(visible.map((run) => run.item_id))].sort()
  const arrivals = new Map<string, InboundPo[]>()
  for (const po of latePos) {
    if (daysBetween(from, po.eta_day) < span) arrivals.set(po.eta_day, [...(arrivals.get(po.eta_day) ?? []), po])
  }

  return (
    <div>
      <div className="overflow-x-auto">
        <div className="relative min-w-[720px] px-5 pb-2">
          <div aria-hidden className={`${ROW} pointer-events-none absolute inset-x-5 inset-y-0`}>
            <div className="relative col-start-2">
              {mondays.map((day) => (
                <span key={day} className="absolute top-8 bottom-2 w-px bg-line" style={{ left: at(daysBetween(from, day)) }} />
              ))}
              <span className="absolute top-6 bottom-2 z-10 w-0.5 -translate-x-px rounded-full bg-accent" style={{ left: at(1) }} />
            </div>
          </div>

          <div className={`${ROW} h-8 text-xs text-ink-3`}>
            <div className="relative col-start-2">
              {mondays.map((day) =>
                px(Math.abs(daysBetween(currentDay, day))) < 56 || px(span - daysBetween(from, day)) < 56 ? null : (
                  <span key={day} className="absolute top-1.5 pl-1.5 font-mono whitespace-nowrap" style={{ left: at(daysBetween(from, day)) }}>
                    {shortDay(day)}
                  </span>
                ),
              )}
              <span className="absolute top-1 z-10 rounded-md rounded-bl-none bg-accent px-1.5 font-mono leading-5 font-medium whitespace-nowrap text-white" style={{ left: at(1) }}>
                {shortDay(currentDay)}
              </span>
            </div>
          </div>

          <div className={`${ROW} h-8 items-center`}>
            <span className="text-xs text-ink-2">Late POs</span>
            <div className="relative h-full">
              {[...arrivals].map(([day, pos]) => (
                <span
                  key={day}
                  title={`${shortDay(day)}: ${pos.map((po) => `${po.po_id} ${po.material_id} ${signedDays(po.delay_days)}`).join(', ')}`}
                  className={`absolute z-10 -translate-x-1/2 rounded-full ${roomy ? 'top-1.5 grid size-5 place-items-center border border-bad/25 bg-bad-soft font-mono text-xs font-medium text-bad' : 'top-3 size-2 bg-bad'}`}
                  style={{ left: at(daysBetween(from, day) + 0.5) }}
                >
                  {roomy && pos.length}
                </span>
              ))}
            </div>
          </div>

          {stages.map((stage) => (
            <div key={stage} className="mt-2 first:mt-0">
              <p className="pb-1 text-xs text-ink-3">{STAGES[stage] ?? stage}</p>
              {lines
                .filter((line) => line.stage === stage)
                .map((line) => (
                  <div key={line.line_id} className={`${ROW} h-9 items-center`}>
                    <span className="flex items-center gap-2 font-mono text-[13px]">
                      <Lamp availableSec={line.available_sec} />
                      {line.line_id}
                    </span>
                    <div className="relative h-7 overflow-hidden rounded-md bg-canvas">
                      {(campaigns.get(line.line_id) ?? [])
                        .filter((campaign) => campaign.start < span)
                        .map((campaign) => {
                          const swatch = itemColor(campaign.itemId)
                          const width = px(Math.min(campaign.end, span) - campaign.start)
                          const label = [campaign.itemId, campaign.itemId.replace(/^(TV|SF_)/, '')].find((text) => fits(text, width))
                          return (
                            <div
                              key={campaign.start}
                              title={campaignTitle(campaign, line.line_id)}
                              className="absolute inset-y-0 flex items-center overflow-hidden rounded border font-mono text-xs whitespace-nowrap transition-[filter] duration-150 hover:brightness-95"
                              style={{ left: at(campaign.start), width: `calc(${at(campaign.end - campaign.start)} - 1px)`, background: swatch.background, borderColor: swatch.border, color: swatch.text }}
                            >
                              {label && <span className="px-1.5">{label}</span>}
                            </div>
                          )
                        })}
                    </div>
                  </div>
                ))}
            </div>
          ))}
        </div>
      </div>
      {items.length > 0 && (
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-line px-5 py-3 text-xs text-ink-2">
          <ItemLegend items={items} />
        </div>
      )}
    </div>
  )
}
