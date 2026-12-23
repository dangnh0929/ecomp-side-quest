import type { ApiError, PlanOption, RescheduleRequest, RescheduleResult } from '../api/client'

export interface Run {
  request: RescheduleRequest
  result: RescheduleResult
}

export interface RunState {
  latest: Run | null
  previous: Run | null
  error: ApiError | null
  running: boolean
}

export const IDLE: RunState = { latest: null, previous: null, error: null, running: false }

export const recommended = (run: Run) =>
  run.result.options.find((option) => option.option_id === run.result.recommended_option_id)!

/** Orders the plan finishes after their ready-by day or not at all. Unfinished orders come first, then the latest. */
export const lateOrders = (option: PlanOption) =>
  option.orders
    .filter((order) => order.completion_day == null || order.days_late > 0)
    .sort((a, b) => Number(a.completion_day != null) - Number(b.completion_day != null) || b.days_late - a.days_late)
