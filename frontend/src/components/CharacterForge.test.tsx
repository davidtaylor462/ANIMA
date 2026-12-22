// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { CharacterForge } from './CharacterForge'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

it('takes a picture only after consent, and offers removal of a custom face', () => {
  const host = document.createElement('div')
  const root = createRoot(host)
  const onRemove = vi.fn()
  act(() => root.render(<CharacterForge custom={false} onUse={() => true} onRemove={onRemove} />))
  const file = host.querySelector<HTMLInputElement>('input[type=file]')!
  expect(file.disabled).toBe(true)
  expect(host.textContent).not.toContain('Use the default face')
  act(() => host.querySelector<HTMLInputElement>('input[type=checkbox]')!.click())
  expect(file.disabled).toBe(false)
  act(() => root.render(<CharacterForge custom onUse={() => true} onRemove={onRemove} />))
  act(() => host.querySelector('button')!.click())
  expect(onRemove).toHaveBeenCalled()
  act(() => root.unmount())
})
