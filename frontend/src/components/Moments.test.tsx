// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { Moments } from './Moments'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

it('says when this browser cannot record, and lets the card be removed', async () => {
  const host = document.createElement('div')
  const root = createRoot(host)
  const onRemove = vi.fn()
  const moments = [{ id: 1, scene: 'rain' as const, caption: 'Listen' }]
  await act(async () => root.render(<Moments moments={moments} character={null} onRemove={onRemove} />))
  expect(host.textContent).toContain('cannot record')
  expect(host.textContent).not.toContain('Recording')
  act(() => host.querySelector('button')!.click())
  expect(onRemove).toHaveBeenCalledWith(1)
  act(() => root.unmount())
})

it('takes no room until there is a clip', () => {
  const host = document.createElement('div')
  const root = createRoot(host)
  act(() => root.render(<Moments moments={[]} character={null} onRemove={() => {}} />))
  expect(host.innerHTML).toBe('')
  act(() => root.unmount())
})
