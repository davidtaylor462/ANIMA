import type { AgentState } from '../transport/events'
import { NEUTRAL, type Pose } from './rig'

export interface Inputs {
  mouth: { open: number; wide: number }
  mood: { pleasure: number; arousal: number; dominance: number } | null
  status: AgentState
  /** Reduced motion: no sway, no nods. */
  still: boolean
}

const BLINK_MS = 200
const NOD_MS = 600
const clamp = (v: number) => Math.max(-1, Math.min(1, v))

/** Turns what is happening into a pose, once per frame. */
export class Animator {
  private pose: Pose = { ...NEUTRAL }
  private last: number | null = null
  private blinkAt: number | null = null
  private nodAt = -Infinity

  constructor(private random: () => number = Math.random) {}

  nod(now: number): void {
    if (now - this.nodAt >= NOD_MS) this.nodAt = now
  }

  step(now: number, { mouth, mood, status, still }: Inputs): Pose {
    const dt = this.last === null ? 16 : Math.min(100, now - this.last)
    this.last = now
    const ease = (key: keyof Pose, target: number, tau: number) => {
      this.pose[key] += (target - this.pose[key]) * (1 - Math.exp(-dt / tau))
    }

    ease('open', mouth.open, mouth.open > this.pose.open ? 30 : 50)
    if (mouth.open === 0 && this.pose.open < 0.03) this.pose.open = 0
    ease('wide', mouth.wide, 80)

    const { pleasure = 0, arousal = 0, dominance = 0 } = mood ?? {}
    ease('smile', clamp(1.2 * pleasure), 400)
    ease('browRaise', clamp(0.6 * arousal + 0.2 * pleasure), 400)
    ease('browTilt', clamp(Math.max(0, -pleasure) + 0.4 * Math.max(0, -dominance)), 400)
    ease('lid', Math.max(0, -arousal), 400)
    ease('gaze', status === 'thinking' ? 0.8 : 0, 200)

    this.blinkAt ??= now + this.gapToBlink()
    const sinceBlink = now - this.blinkAt
    this.pose.blink = sinceBlink > 0 && sinceBlink < BLINK_MS ? Math.sin((Math.PI * sinceBlink) / BLINK_MS) : 0
    if (sinceBlink >= BLINK_MS) this.blinkAt = now + this.gapToBlink()

    // Idle movement: livelier when aroused, quieter while attending to the user.
    const lively = still ? 0 : (status === 'listening' ? 0.6 : 1) * (1 + 0.8 * arousal)
    const since = now - this.nodAt
    const nod = !still && since < NOD_MS ? Math.sin((Math.PI * since) / NOD_MS) : 0
    this.pose.dx = lively * 0.025 * Math.sin(now / 2900)
    this.pose.dy = lively * 0.015 * Math.sin(now / 1100) + 0.13 * nod
    this.pose.roll = lively * 0.012 * Math.sin(now / 3700)
    return { ...this.pose }
  }

  private gapToBlink(): number {
    return 2200 + 3600 * this.random()
  }
}
