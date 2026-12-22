import { describe, expect, it } from 'vitest'
import { Animator, type Inputs } from './animator'

const quiet: Inputs = { mouth: { open: 0, wide: 0 }, mood: null, status: 'listening', still: false }
const mood = (pleasure: number, arousal = 0, dominance = 0) => ({ pleasure, arousal, dominance })

function run(animator: Animator, from: number, to: number, inputs: Partial<Inputs> = {}) {
  const poses = []
  for (let t = from; t <= to; t += 16) poses.push({ t, ...animator.step(t, { ...quiet, ...inputs }) })
  return poses
}

describe('Animator', () => {
  it('closes the mouth soon after the sound stops', () => {
    const a = new Animator(() => 0.5)
    const talking = run(a, 0, 500, { mouth: { open: 1, wide: 0 } })
    expect(talking.at(-1)!.open).toBeGreaterThan(0.9)
    expect(run(a, 516, 716).at(-1)!.open).toBe(0)
  })

  it('shows the mood, and nothing without one', () => {
    const last = (m: Inputs['mood']) => run(new Animator(() => 0.5), 0, 1000, { mood: m }).at(-1)!
    expect(last(mood(0.7)).smile).toBeGreaterThan(0.4)
    expect(last(mood(-0.7)).smile).toBeLessThan(-0.4)
    expect(last(mood(-0.7)).browTilt).toBeGreaterThan(0.3)
    expect([last(null).smile, last(null).browRaise, last(null).browTilt]).toEqual([0, 0, 0])
  })

  it('blinks every few seconds, briefly', () => {
    const poses = run(new Animator(() => 0.5), 0, 20000)
    const starts = poses.filter((p, i) => i > 0 && p.blink > 0 && poses[i - 1].blink === 0).map((p) => p.t)
    expect(starts.length).toBeGreaterThanOrEqual(3)
    starts.slice(1).forEach((t, i) => expect(t - starts[i]).toBeGreaterThan(2000))
    starts.slice(1).forEach((t, i) => expect(t - starts[i]).toBeLessThan(6500))
    expect(poses.filter((p) => p.blink > 0).length / starts.length).toBeLessThan(20)
    expect(Math.max(...poses.map((p) => p.blink))).toBeGreaterThan(0.8)
  })

  it('nods once, down and back', () => {
    const a = new Animator(() => 0.5)
    const flat = { still: true }
    run(a, 0, 100, flat)
    a.nod(100)
    const poses = run(a, 116, 900, flat)
    expect(Math.max(...poses.map((p) => p.dy))).toBe(0) // reduced motion: no nod
    a.nod(1000)
    const nodding = run(a, 1000, 1800)
    expect(Math.max(...nodding.map((p) => p.dy))).toBeGreaterThan(0.08)
    expect(Math.abs(nodding.at(-1)!.dy)).toBeLessThan(0.03)
  })

  it('looks aside while thinking and holds still when asked', () => {
    expect(run(new Animator(() => 0.5), 0, 1000, { status: 'thinking' }).at(-1)!.gaze).toBeGreaterThan(0.5)
    const still = run(new Animator(() => 0.5), 0, 5000, { still: true, mood: mood(0, 1) })
    expect(still.every((p) => p.dx === 0 && p.dy === 0 && p.roll === 0)).toBe(true)
  })
})
