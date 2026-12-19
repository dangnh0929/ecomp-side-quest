const LABELS: Record<string, string> = {
  'Lớn': 'Large',
  'Nhỏ': 'Small',
  'đã duyệt': 'Approved',
  'đề xuất': 'Proposed',
  'chờ thông quan': 'Awaiting customs clearance',
  'tàu trễ lịch': 'Vessel behind schedule',
  'đổi tuyến': 'Route change',
  'hãng tàu cập nhật ETA': 'Carrier updated ETA',
  'tắc cảng': 'Port congestion',
}

export const label = (value: string | null | undefined) => (value == null ? '—' : (LABELS[value.normalize('NFC')] ?? value))
