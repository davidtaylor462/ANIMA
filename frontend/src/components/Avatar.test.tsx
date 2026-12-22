// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { createRenderer } from '../avatar/renderer'
import { Avatar } from './Avatar'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const character = {
  picture: {} as TexImageSource,
  rig: {
    width: 100, height: 100,
    eyes: [{ x0: 30, x1: 42, y0: 40, y1: 46 }, { x0: 58, x1: 70, y0: 40, y1: 46 }] as const,
    brows: [35, 35] as [number, number],
    mouth: { x0: 40, x1: 60, y: 65 },
    chin: 80,
    face: { x0: 22, x1: 78 },
  },
}

it('says so, without breaking, when the browser cannot draw it', () => {
  HTMLCanvasElement.prototype.getContext = vi.fn(() => null) as never
  expect(createRenderer(document.createElement('canvas'), character as never)).toBeNull()
  const host = document.createElement('div')
  const root = createRoot(host)
  act(() => root.render(<Avatar character={character as never} mood={null} status="listening" decision={null} />))
  expect(host.textContent).toContain('cannot draw')
  act(() => root.unmount())
})
