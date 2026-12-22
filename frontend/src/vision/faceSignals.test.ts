import { describe, expect, it } from 'vitest'
import { faceSignals } from './faceSignals'

const face = (scores: Record<string, number>) =>
  faceSignals(Object.entries(scores).map(([categoryName, score]) => ({ categoryName, score })))

describe('faceSignals', () => {
  it('is zero for a resting face', () => {
    expect(face({})).toEqual({ valence: 0, arousal: 0 })
  })
  it('reads a smile as positive and a frown as negative', () => {
    expect(face({ mouthSmileLeft: 0.8, mouthSmileRight: 0.8 }).valence).toBeGreaterThan(0.5)
    expect(face({ mouthFrownLeft: 0.5, mouthFrownRight: 0.5, browDownLeft: 0.6, browDownRight: 0.6 }).valence)
      .toBeLessThan(-0.5)
  })
  it('reads wide eyes and an open mouth as alert, within range', () => {
    const s = face({ eyeWideLeft: 1, eyeWideRight: 1, jawOpen: 1, browInnerUp: 1 })
    expect(s.arousal).toBe(1)
  })
})
