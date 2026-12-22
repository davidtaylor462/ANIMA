/** Reduces MediaPipe's 52 expression scores to two numbers. Only these leave the browser. */
export interface FaceSignals {
  valence: number // -1 frown .. 1 smile
  arousal: number // alertness
}

const clamp = (v: number) => Math.max(-1, Math.min(1, v))
const round = (v: number) => Math.round(v * 100) / 100

export function faceSignals(categories: { categoryName: string; score: number }[]): FaceSignals {
  const scores = new Map(categories.map((c) => [c.categoryName, c.score]))
  const of = (name: string) => scores.get(name) ?? 0
  const both = (name: string) => (of(`${name}Left`) + of(`${name}Right`)) / 2
  return {
    valence: round(clamp((both('mouthSmile') - both('mouthFrown') - 0.5 * both('browDown')) * 1.5)),
    arousal: round(clamp(both('eyeWide') + 0.5 * of('jawOpen') + 0.5 * of('browInnerUp'))),
  }
}
