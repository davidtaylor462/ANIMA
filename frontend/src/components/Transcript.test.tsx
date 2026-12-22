// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it } from 'vitest'
import { Transcript } from './Transcript'

it('survives a browser whose scrollIntoView returns a promise', () => {
  ;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  Element.prototype.scrollIntoView = (() => Promise.resolve()) as never
  const host = document.createElement('div')
  const root = createRoot(host)
  const line = { role: 'user' as const, turnId: 1, text: 'hi', final: true, interrupted: false }

  act(() => root.render(<Transcript lines={[]} />))
  act(() => root.render(<Transcript lines={[line]} />)) // re-running the effect calls the old "cleanup"

  expect(host.textContent).toContain('hi')
  act(() => root.unmount())
})
