import type { DailySummary, RescheduleRequest } from '../api/client'

export type WhatIf = Omit<RescheduleRequest, 'current_day'>

export const NO_WHAT_IFS: WhatIf = { delay_overrides: [], deadline_extensions: [], weight_overrides: [] }

export const upsert = <T>(list: T[], item: T, key: keyof T) => {
  const index = list.findIndex((entry) => entry[key] === item[key])
  return index === -1 ? [...list, item] : list.map((entry, i) => (i === index ? item : entry))
}

export function pruneWhatIf(whatIf: WhatIf, summary: DailySummary): WhatIf {
  const pos = new Set(summary.inbound_pos.map((po) => po.po_id))
  const orders = new Set(summary.orders.map((order) => order.order_id))
  return {
    delay_overrides: whatIf.delay_overrides.filter((override) => pos.has(override.po_id) && override.new_eta_day >= summary.current_day),
    deadline_extensions: whatIf.deadline_extensions.filter((override) => orders.has(override.order_id)),
    weight_overrides: whatIf.weight_overrides.filter((override) => orders.has(override.order_id)),
  }
}

export const whatIfCount = (whatIf: WhatIf) =>
  whatIf.delay_overrides.length + whatIf.deadline_extensions.length + whatIf.weight_overrides.length
