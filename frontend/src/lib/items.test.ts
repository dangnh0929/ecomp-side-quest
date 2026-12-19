import { describe, expect, it } from 'vitest'
import { itemColor, itemFamily } from './items'

describe('itemColor', () => {
  it('gives one hue per screen size and one tint per grade', () => {
    expect(itemColor('TV55_ECO').background).not.toBe(itemColor('TV55_VIP').background)
    expect(itemColor('TV55_ECO').text).toBe(itemColor('TV55_STD').text)
    expect(itemColor('TV43_ECO').text).not.toBe(itemColor('TV55_ECO').text)
  })

  it('falls back to a neutral swatch for ids outside the TV<size>_<grade> pattern', () => {
    expect(itemColor('SF_PANEL_55')).toEqual(itemColor('UNKNOWN'))
  })
})

describe('itemFamily', () => {
  it('groups items by screen size for the legend', () => {
    expect(itemFamily('TV65_VIP')).toBe('65 in')
    expect(itemFamily('SF_PANEL_55')).toBe('Other')
  })
})
