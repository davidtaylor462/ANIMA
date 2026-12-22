import { useEffect, useRef, useState } from 'react'
import { Animator } from '../avatar/animator'
import { defaultCharacter } from '../avatar/defaultCharacter'
import { mouthShape } from '../avatar/mouth'
import { createRenderer, type Character } from '../avatar/renderer'
import type { Mood, TurnDecision } from '../state/session'
import type { AgentState } from '../transport/events'

interface Props {
  /** Absent: Anima's own face. */
  character?: Character | null
  /** Her voice; without it the face only idles. */
  stream?: MediaStream | null
  mood: Mood | null
  status: AgentState
  decision: TurnDecision | null
}

/** Reads the sound being played. Returns the mouth shape for this instant. */
function listen(stream: MediaStream) {
  const context = new AudioContext()
  void context.resume()
  const analyser = context.createAnalyser()
  analyser.fftSize = 1024
  analyser.smoothingTimeConstant = 0.4
  context.createMediaStreamSource(stream).connect(analyser)
  const samples = new Float32Array(analyser.fftSize)
  const spectrum = new Uint8Array(analyser.frequencyBinCount)
  return {
    mouth() {
      analyser.getFloatTimeDomainData(samples)
      analyser.getByteFrequencyData(spectrum)
      return mouthShape(samples, spectrum, context.sampleRate)
    },
    close: () => void context.close(),
  }
}

export function Avatar({ character, stream, mood, status, decision }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [unsupported, setUnsupported] = useState(false)
  const animator = useRef(new Animator())
  const ears = useRef<ReturnType<typeof listen> | null>(null)
  // The frame loop reads the latest values without restarting.
  const latest = useRef({ mood, status })
  latest.current = { mood, status }

  // Browsers allow only a few WebGL contexts, so a face that is gone must give its one back.
  useEffect(() => {
    const element = canvas.current!
    return () => {
      // Later, so that a development remount of the same canvas keeps it.
      setTimeout(() => {
        if (!element.isConnected) element.getContext('webgl')?.getExtension('WEBGL_lose_context')?.loseContext()
      })
    }
  }, [])

  useEffect(() => {
    if (!stream) return
    ears.current = listen(stream)
    return () => {
      ears.current?.close()
      ears.current = null
    }
  }, [stream])

  useEffect(() => {
    if (decision?.decision === 'listening_sound') animator.current.nod(performance.now())
  }, [decision])
  useEffect(() => {
    if (status === 'thinking') animator.current.nod(performance.now())
  }, [status])

  useEffect(() => {
    const renderer = createRenderer(canvas.current!, character ?? defaultCharacter())
    setUnsupported(!renderer)
    if (!renderer) return
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    let frame = requestAnimationFrame(function draw(now) {
      const { mood, status } = latest.current
      const mouth = ears.current?.mouth() ?? { open: 0, wide: 0 }
      renderer.draw(animator.current.step(now, { mouth, mood, status, still: reduced?.matches ?? false }))
      frame = requestAnimationFrame(draw)
    })
    return () => {
      cancelAnimationFrame(frame)
      renderer.dispose()
    }
  }, [character])

  return (
    <div className="rounded-xl border border-slate-800 bg-radial from-slate-800 to-slate-950">
      <canvas ref={canvas} role="img" aria-label="Anima" className="mx-auto aspect-square w-full max-w-md" />
      {unsupported && <p className="p-3 text-center text-sm text-slate-500">This browser cannot draw the avatar.</p>}
    </div>
  )
}
