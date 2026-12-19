export interface Swatch {
  background: string
  border: string
  text: string
}

type Grade = 'ECO' | 'STD' | 'VIP'

const tints = (eco: string, std: string, vip: string, borders: [string, string, string], ink: string): Record<Grade, Swatch> => ({
  ECO: { background: eco, border: borders[0], text: ink },
  STD: { background: std, border: borders[1], text: ink },
  VIP: { background: vip, border: borders[2], text: '#ffffff' },
})

const BY_SIZE: Record<string, Record<Grade, Swatch>> = {
  '43': tints('#e6f4f1', '#c6e8e1', '#13806f', ['#a7d8cf', '#8fcfc2', '#0f6b5d'], '#0b4f47'),
  '55': tints('#e9eefc', '#cfdaf8', '#2c55c9', ['#b7c8f3', '#9db3ee', '#2448ad'], '#1b3d91'),
  '65': tints('#fbeee6', '#f6d8c5', '#c0531f', ['#f0c3a8', '#e9ae8a', '#a8461a'], '#7a2e0b'),
}

const NEUTRAL: Swatch = { background: '#eef0f3', border: '#cfd4dc', text: '#2b313a' }

const PATTERN = /^TV(\d{2})_(ECO|STD|VIP)$/

export function itemColor(itemId: string): Swatch {
  const match = PATTERN.exec(itemId)
  return (match && BY_SIZE[match[1]]?.[match[2] as Grade]) || NEUTRAL
}

export function itemFamily(itemId: string) {
  const match = PATTERN.exec(itemId)
  return match && BY_SIZE[match[1]] ? `${match[1]} in` : 'Other'
}
