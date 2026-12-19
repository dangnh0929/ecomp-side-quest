import { describe, expect, test } from 'vitest'
import { toApiError } from './client'

describe('toApiError', () => {
  test('uses a plain detail message', () => {
    const error = toApiError(501, { detail: 'the AI engine is not connected yet' })

    expect([error.status, error.message, error.issues]).toEqual([501, 'the AI engine is not connected yet', []])
  })

  test('keeps the contract issues of an invalid scenario', () => {
    const issue = { file: 'input_orders.xlsx', sheet: 'orders', row: 2, column: 'qty', message: 'bad' }

    const error = toApiError(422, { detail: { message: "scenario 'example' does not match", issues: [issue] } })

    expect([error.message, error.issues]).toEqual(["scenario 'example' does not match", [issue]])
  })

  test('joins request validation errors with their field', () => {
    const detail = [
      { loc: ['body', 'deadline_extensions', 0, 'extra_days'], msg: 'Input should be greater than 0', type: 'greater_than' },
      { loc: ['query', 'current_day'], msg: 'Input should be a valid date', type: 'date_parsing' },
    ]

    expect(toApiError(422, { detail }).message).toBe(
      'deadline_extensions.0.extra_days: Input should be greater than 0; current_day: Input should be a valid date',
    )
  })

  test('falls back to the status when the body is not JSON', () => {
    expect(toApiError(500, null).message).toContain('HTTP 500')
  })
})
