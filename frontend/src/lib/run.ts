import type { ApiError, RescheduleRequest, RescheduleResult } from '../api/client'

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
