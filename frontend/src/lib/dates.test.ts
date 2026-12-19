import { describe, expect, test } from 'vitest'
import { addDays, dayRange, daysBetween } from './dates'

describe('ISO day arithmetic', () => {
  test('adds days across month and year ends', () => {
    expect(addDays('2026-12-30', 3)).toBe('2027-01-02')
    expect(addDays('2027-03-01', -1)).toBe('2027-02-28')
  })

  test('counts whole days between two ISO days', () => {
    expect(daysBetween('2026-12-14', '2027-03-07')).toBe(83)
    expect(daysBetween('2026-12-19', '2026-12-14')).toBe(-5)
  })

  test('lists every day of an inclusive range', () => {
    expect(dayRange('2026-12-30', '2027-01-02')).toEqual(['2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02'])
    expect(dayRange('2027-01-02', '2026-12-30')).toEqual([])
  })
})
