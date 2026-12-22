import { expect, it } from 'vitest'
import { percentile } from './stats'

it('percentile is nearest rank', () => {
  expect(percentile([400, 100, 300, 200], 50)).toBe(200)
  expect(percentile([100, 200, 300, 400], 95)).toBe(400)
  expect(percentile([], 50)).toBeNull()
})
