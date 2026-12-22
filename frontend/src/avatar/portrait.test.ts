import { describe, expect, it } from 'vitest'
import { judge, maskKeepsFace, rigFromFace, uprightCrop, type Face } from './portrait'

/** A level, front-facing face in a 1000 x 1000 picture, 400 px wide. */
const POINTS: Record<number, [number, number]> = {
  33: [380, 450], 133: [450, 450], 159: [415, 438], 145: [415, 462],
  362: [550, 450], 263: [620, 450], 386: [585, 438], 374: [585, 462],
  105: [415, 405], 334: [585, 405], 61: [440, 610], 291: [560, 610], 13: [500, 606], 14: [500, 614],
  152: [500, 720], 234: [300, 480], 454: [700, 480], 1: [500, 530],
}

function face(change: Record<number, [number, number]> = {}, shapes: Record<string, number> = {}): Face {
  const landmarks = Array.from({ length: 478 }, () => ({ x: 0.5, y: 0.5 }))
  for (const [index, [x, y]] of Object.entries({ ...POINTS, ...change })) landmarks[+index] = { x: x / 1000, y: y / 1000 }
  return { landmarks, blendshapes: Object.entries(shapes).map(([categoryName, score]) => ({ categoryName, score })) }
}

const reason = (faces: Face[], width = 1000) => {
  const verdict = judge(faces, width, 1000)
  return verdict.ok ? 'ok' : verdict.reason
}

describe('judge', () => {
  it('accepts a plain face, smiling included', () => {
    expect(reason([face({}, { mouthSmileLeft: 0.9, eyeBlinkLeft: 0.2, jawOpen: 0.2 })])).toBe('ok')
  })
  it('says why a picture will not do', () => {
    expect(reason([])).toMatch(/no face/i)
    expect(reason([face(), face()])).toMatch(/more than one/i)
    expect(reason([face()], 300)).toMatch(/too small/i)
    expect(reason([face({ 1: [580, 530] })])).toMatch(/turned/i)
    expect(reason([face({}, { eyeBlinkRight: 0.7 })])).toMatch(/eyes/i)
    expect(reason([face({}, { jawOpen: 0.5 })])).toMatch(/mouth/i)
  })
})

describe('rigFromFace', () => {
  it('takes the features from their landmarks', () => {
    const rig = rigFromFace(face().landmarks, 1000, 1000)
    expect(rig.eyes[0]).toEqual({ x0: 380, x1: 450, y0: 438, y1: 462 })
    expect(rig.eyes[1]).toEqual({ x0: 550, x1: 620, y0: 438, y1: 462 })
    expect([rig.brows, rig.mouth, rig.chin, rig.face]).toEqual([
      [405, 405], { x0: 440, x1: 560, y: 610 }, 720, { x0: 300, x1: 700 },
    ])
  })
})

describe('uprightCrop', () => {
  it('frames the face', () => {
    const crop = uprightCrop(face().landmarks, 1000, 1000)
    expect([crop.angle, crop.cx, crop.size]).toEqual([0, 500, 900])
    expect(crop.cy).toBeCloseTo(495, 0)
  })
  it('gives the angle that levels a tilted face', () => {
    const tilted = face({ 33: [380, 420], 133: [450, 438], 362: [550, 462], 263: [620, 480] })
    expect(uprightCrop(tilted.landmarks, 1000, 1000).angle).toBeCloseTo(Math.atan2(42, 170), 3)
  })
})

describe('maskKeepsFace', () => {
  const rig = rigFromFace(face().landmarks, 1000, 1000)
  /** A 100 x 100 mask: the person wherever `kept` says, in picture coordinates. */
  const mask = (kept: (x: number, y: number) => boolean) =>
    Float32Array.from({ length: 10000 }, (_, i) => (kept((i % 100) * 10 + 5, Math.floor(i / 100) * 10 + 5) ? 1 : 0))
  const person = (x: number, y: number) => x > 250 && x < 750 && y > 250
  const usable = (kept: (x: number, y: number) => boolean) => maskKeepsFace(mask(kept), 100, 100, rig)

  it('accepts a mask that keeps the person', () => {
    expect(usable(person)).toBe(true)
  })
  it('refuses one that eats into the face, or removes nearly nothing or everything', () => {
    expect(usable((x, y) => person(x, y) && !(x < 470 && y < 500))).toBe(false) // a hole over one eye
    expect(usable((x, y) => person(x, y) && !(x > 600 && y > 550 && y < 700))).toBe(false) // a cheek
    expect(usable(() => true)).toBe(false)
    expect(usable(() => false)).toBe(false)
  })
})
