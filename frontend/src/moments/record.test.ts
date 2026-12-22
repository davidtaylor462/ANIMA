import { expect, it, vi } from 'vitest'
import { record } from './record'

const made = vi.hoisted(() => vi.fn(() => null))
vi.mock('../avatar/renderer', () => ({ createRenderer: made }))

it('does no work for a clip nobody wants any more', async () => {
  vi.stubGlobal('document', { createElement: () => ({}) })
  await expect(record({} as never, 'rain', 'x', () => false)).rejects.toThrow('not wanted')
  expect(made).not.toHaveBeenCalled()
  vi.unstubAllGlobals()
})
