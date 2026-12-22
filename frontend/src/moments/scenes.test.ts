import { describe, expect, it } from 'vitest'
import { pickType } from './record'
import { drawBack, drawFront, SCENES, SIZE, wrap } from './scenes'

/** A canvas context that only counts what is asked of it. */
function context() {
  let painted = 0
  const gradient = { addColorStop: () => {} }
  const c = new Proxy({} as Record<string, unknown>, {
    get: (target, key: string) =>
      key in target ? target[key]
        : key.startsWith('create') ? () => gradient
          : key === 'measureText' ? (text: string) => ({ width: text.length * 20 })
            : () => { if (/^(fill|stroke)/.test(key)) painted++ },
  })
  return { c: c as unknown as CanvasRenderingContext2D, painted: () => painted }
}

describe('scenes', () => {
  it('draws each one, back and front, and keeps moving', () => {
    for (const scene of Object.keys(SCENES)) {
      const { c, painted } = context()
      for (const t of [0, 1500, 6000]) {
        drawBack(c, scene as keyof typeof SCENES, t)
        drawFront(c, scene as keyof typeof SCENES, t, 'A caption')
      }
      expect(painted(), scene).toBeGreaterThan(20)
      expect(SIZE).toBe(512)
    }
  })

  it('wraps a long caption into at most three lines', () => {
    const measure = (text: string) => text.length * 20
    expect(wrap('short one', measure, 460)).toEqual(['short one'])
    const lines = wrap('word '.repeat(40).trim(), measure, 200)
    expect(lines).toHaveLength(3)
    lines.forEach((line) => expect(measure(line)).toBeLessThanOrEqual(200))
    expect(wrap('x'.repeat(80), measure, 200)[0].length).toBeLessThanOrEqual(10)
  })
})

describe('pickType', () => {
  it('prefers WebM, falls back to MP4, and admits when there is neither', () => {
    expect(pickType(() => true)).toContain('webm')
    expect(pickType((t) => t === 'video/mp4')).toBe('video/mp4')
    expect(pickType(() => false)).toBeNull()
  })
})
