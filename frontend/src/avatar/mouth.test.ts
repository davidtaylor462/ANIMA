import { describe, expect, it } from 'vitest'
import { mouthShape } from './mouth'

const wave = (level: number) => Float32Array.from({ length: 1024 }, (_, i) => level * Math.SQRT2 * Math.sin(i / 7))
const spectrum = (hz: number) => {
  const bins = new Uint8Array(512)
  bins[Math.round(hz / (48000 / 1024))] = 200
  return bins
}

describe('mouthShape', () => {
  it('is closed in silence and opens more when louder', () => {
    const open = (level: number) => mouthShape(wave(level), spectrum(500), 48000).open
    expect(open(0)).toBe(0)
    expect(open(0.03)).toBeGreaterThan(0)
    expect(open(0.12)).toBeGreaterThan(open(0.03))
    expect(open(0.9)).toBe(1)
  })
  it('is rounder for low sounds and wider for high ones', () => {
    expect(mouthShape(wave(0.1), spectrum(400), 48000).wide).toBeLessThan(0)
    expect(mouthShape(wave(0.1), spectrum(2500), 48000).wide).toBeGreaterThan(0)
  })
})
