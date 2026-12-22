/** Draws a scene with her face and records it. */
import { Animator } from '../avatar/animator'
import { createRenderer, type Character } from '../avatar/renderer'
import { drawBack, drawFront, SCENES, SIZE, type Scene } from './scenes'

const CLIP_MS = 6000
const FRAME_MS = 33

export function pickType(supported: (type: string) => boolean): string | null {
  return ['video/webm;codecs=vp9', 'video/webm;codecs=vp8', 'video/webm', 'video/mp4'].find(supported) ?? null
}

export const canRecord = () =>
  typeof MediaRecorder !== 'undefined' &&
  pickType((t) => MediaRecorder.isTypeSupported(t)) !== null &&
  'captureStream' in HTMLCanvasElement.prototype

let queue: Promise<unknown> = Promise.resolve()

/** One at a time: each needs its own drawing surface and keeps the processor busy. */
export function record(character: Character, scene: Scene, caption: string, wanted = () => true): Promise<Blob> {
  const made = queue.then(() => make(character, scene, caption, wanted))
  queue = made.catch(() => {})
  return made
}

async function make(character: Character, scene: Scene, caption: string, wanted: () => boolean): Promise<Blob> {
  if (!wanted()) throw new Error('not wanted')
  const face = document.createElement('canvas')
  const renderer = createRenderer(face, character)
  if (!renderer) throw new Error('cannot draw')
  const frame = document.createElement('canvas')
  frame.width = frame.height = SIZE
  const c = frame.getContext('2d')!
  const animator = new Animator()
  const inputs = { mouth: { open: 0, wide: 0 }, mood: SCENES[scene].mood, status: 'listening' as const, still: false }
  const started = performance.now()
  const paint = () => {
    const t = performance.now() - started
    renderer.draw(animator.step(performance.now(), inputs))
    drawBack(c, scene, t)
    c.drawImage(face, 0, 0, SIZE, SIZE)
    drawFront(c, scene, t, caption)
  }
  let timer: ReturnType<typeof setInterval> | undefined
  let stream: MediaStream | undefined
  try {
    paint()
    const type = pickType((t) => MediaRecorder.isTypeSupported(t))!
    stream = frame.captureStream(30)
    const recorder = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: 2_500_000 })
    const parts: Blob[] = []
    recorder.ondataavailable = (e) => parts.push(e.data)
    const finished = new Promise<void>((resolve, reject) => {
      recorder.onstop = () => resolve()
      recorder.onerror = () => reject(new Error('recording failed'))
    })
    recorder.start()
    // A timer, not animation frames: those stop in a hidden tab.
    timer = setInterval(() => {
      paint()
      const over = performance.now() - started >= CLIP_MS || !wanted() // removed: make way for the next
      if (over && recorder.state === 'recording') recorder.stop()
    }, FRAME_MS)
    await finished
    const clip = new Blob(parts, { type })
    if (!clip.size) throw new Error('nothing was recorded')
    return clip
  } finally {
    clearInterval(timer)
    stream?.getTracks().forEach((track) => track.stop())
    renderer.dispose()
    face.getContext('webgl')?.getExtension('WEBGL_lose_context')?.loseContext()
  }
}
