import type { components } from './schema'

type Schemas = components['schemas']
export type DailySummary = Schemas['DailySummary']
export type OrderView = Schemas['OrderView']
export type InboundPo = Schemas['InboundPo']
export type LineView = Schemas['LineView']
export type RescheduleRequest = Schemas['RescheduleRequest']
export type RescheduleResult = Schemas['RescheduleResult']
export type PlanOption = Schemas['PlanOption']
export type PlanKpis = Schemas['PlanKpis']
export type ProductionRun = Schemas['ProductionRun']

export interface DatasetIssue {
  file: string
  sheet: string | null
  row: number | null
  column: string | null
  message: string
}

export class ApiError extends Error {
  readonly status: number
  readonly issues: DatasetIssue[]

  constructor(status: number, message: string, issues: DatasetIssue[] = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.issues = issues
  }
}

interface FieldError {
  loc: (string | number)[]
  msg: string
}

export function toApiError(status: number, body: unknown): ApiError {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return new ApiError(status, detail)
  if (Array.isArray(detail)) {
    const fields = (detail as FieldError[]).map((error) => `${error.loc.slice(1).join('.')}: ${error.msg}`)
    return new ApiError(status, fields.join('; '))
  }
  if (detail && typeof detail === 'object' && 'message' in detail) {
    const { message, issues } = detail as { message: string; issues?: DatasetIssue[] }
    return new ApiError(status, message, issues ?? [])
  }
  return new ApiError(status, `Request failed (HTTP ${status}). Check that the backend is running and read its log.`)
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch {
    throw new ApiError(0, 'Cannot reach the backend. Start it as docs/DEVELOPING.md describes.')
  }
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) throw toApiError(response.status, body)
  return body as T
}

const scenarioPath = (scenario: string) => `/api/scenarios/${encodeURIComponent(scenario)}`

export const api = {
  scenarios: () => call<string[]>('/api/scenarios'),
  dailySummary: (scenario: string, currentDay?: string) =>
    call<DailySummary>(`${scenarioPath(scenario)}/daily-summary${currentDay ? `?current_day=${currentDay}` : ''}`),
  reschedule: (scenario: string, request: RescheduleRequest) =>
    call<RescheduleResult>(`${scenarioPath(scenario)}/reschedule`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
    }),
}

export const asApiError = (error: unknown) =>
  error instanceof ApiError ? error : new ApiError(0, error instanceof Error ? error.message : String(error))
