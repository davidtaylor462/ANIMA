import { describe, expect, it } from 'vitest'
import { buildMesh, deform } from './mesh'
import { NEUTRAL, type Pose, type Rig } from './rig'

const rig: Rig = {
  width: 768, height: 768,
  eyes: [{ x0: 260, x1: 330, y0: 320, y1: 350 }, { x0: 438, x1: 508, y0: 320, y1: 350 }],
  brows: [295, 295],
  mouth: { x0: 320, x1: 448, y: 470 },
  chin: 560,
  face: { x0: 210, x1: 558 },
}
const mesh = buildMesh(rig)
const count = mesh.rest.length / 2
const moved = (pose: Partial<Pose>, m = mesh) => deform(m, { ...NEUTRAL, ...pose })
const where = (test: (x: number, y: number) => boolean) =>
  Array.from({ length: count }, (_, i) => i).filter((i) => test(mesh.rest[2 * i], mesh.rest[2 * i + 1]))
const centre = 384
const lips = where((x, y) => Math.abs(x - centre) < 1 && Math.abs(y - 470) < 0.01)

describe('mesh', () => {
  it('is the picture itself at rest', () => {
    const out = moved({})
    out.forEach((v, i) => expect(v).toBeCloseTo(mesh.rest[i], 3))
  })

  it('opens the mouth downwards and leaves the frame alone', () => {
    const out = moved({ open: 1 })
    const ys = lips.map((i) => out[2 * i + 1])
    expect(Math.max(...ys) - Math.min(...ys)).toBeGreaterThan(25)
    expect(Math.min(...ys)).toBeGreaterThan(468)
    for (const i of where((_, y) => y === 0 || y === 768)) expect(out[2 * i + 1]).toBeCloseTo(mesh.rest[2 * i + 1], 3)
    const corner = where((x, y) => Math.abs(x - 320) < 1 && Math.abs(y - 470) < 0.01).map((i) => out[2 * i + 1])
    expect(Math.max(...corner) - Math.min(...corner)).toBeLessThan(0.5)
  })

  it('closes both eyes to a line', () => {
    const out = moved({ blink: 1 })
    for (const x of [295, 473]) {
      const lidded = where((vx, vy) => Math.abs(vx - x) < 1 && (vy === 320 || vy === 350)).map((i) => out[2 * i + 1])
      expect(lidded.length).toBeGreaterThan(1)
      expect(Math.max(...lidded) - Math.min(...lidded)).toBeLessThan(1)
    }
  })

  it('lifts the mouth corners to smile', () => {
    const corner = where((x, y) => Math.abs(x - 320) < 1 && Math.abs(y - 470) < 0.01)[0]
    expect(moved({ smile: 1 })[2 * corner + 1]).toBeLessThan(462)
    expect(moved({ smile: -1 })[2 * corner + 1]).toBeGreaterThan(478)
  })

  it('never folds over, whatever the pose and proportions', () => {
    const tight: Rig = { ...rig, chin: 500, height: 520, brows: [319, 319] }
    for (const r of [rig, tight]) {
      const m = buildMesh(r)
      for (let bits = 0; bits < 256; bits++) {
        const v = (bit: number) => (bits & (1 << bit) ? 1 : -1)
        const out = moved({
          open: Math.max(0, v(0)), wide: v(1), smile: v(2), blink: Math.max(0, v(3)), browRaise: v(4),
          browTilt: v(5), dy: v(6) * 0.15, roll: v(7) * 0.05,
        }, m)
        for (const column of m.columns) {
          for (let k = 1; k < column.length; k++) {
            expect(out[2 * column[k] + 1]).toBeGreaterThanOrEqual(out[2 * column[k - 1] + 1] - 0.01)
          }
        }
      }
    }
  })
})
