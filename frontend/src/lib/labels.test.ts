import { describe, expect, it } from 'vitest'
import { label } from './labels'

describe('label', () => {
  it('translates workbook values whatever their Unicode normalization', () => {
    expect(label('Lớn')).toBe('Large')
    expect(label('Lớn'.normalize('NFD'))).toBe('Large')
    expect(label('tàu trễ lịch'.normalize('NFD'))).toBe('Vessel behind schedule')
  })

  it('shows unknown values unchanged and missing values as a dash', () => {
    expect(label('sea')).toBe('sea')
    expect(label(null)).toBe('—')
  })
})
