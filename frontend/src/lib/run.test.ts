import { expect, test } from 'vitest'
import type { PlanOption } from '../api/client'
import { lateOrders } from './run'

test('lateOrders keeps late and unfinished orders, unfinished first, then the latest', () => {
  const option = {
    orders: [
      { order_id: 'ON_TIME', completion_day: '2027-01-02', days_late: 0 },
      { order_id: 'LATE_2', completion_day: '2027-01-04', days_late: 2 },
      { order_id: 'LATE_9', completion_day: '2027-01-11', days_late: 9 },
      { order_id: 'UNFINISHED', completion_day: null, days_late: 0 },
    ],
  } as unknown as PlanOption

  expect(lateOrders(option).map((order) => order.order_id)).toEqual(['UNFINISHED', 'LATE_9', 'LATE_2'])
})
