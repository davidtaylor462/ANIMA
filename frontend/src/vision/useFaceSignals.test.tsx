// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useFaceSignals } from './useFaceSignals'

const detect = vi.fn()
const close = vi.fn()
let failToLoad = false
vi.mock('@mediapipe/tasks-vision', () => ({
  FilesetResolver: { forVisionTasks: async () => ({}) },
  FaceLandmarker: {
    createFromOptions: async () => {
      if (failToLoad) throw new Error('missing')
      return { detectForVideo: detect, close }
    },
  },
}))

const stop = vi.fn()
const stream = { getTracks: () => [{ stop }] }
const getUserMedia = vi.fn()

function Probe(props: { on: boolean; send: (m: unknown) => void }) {
  const note = useFaceSignals(props.on, video, props.send)
  return <p>{note}</p>
}
const video = { current: null as HTMLVideoElement | null }

const settle = () => act(async () => void (await vi.advanceTimersByTimeAsync(600)))

describe('useFaceSignals', () => {
  beforeEach(() => {
    ;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
    vi.useFakeTimers()
    failToLoad = false
    stop.mockClear()
    close.mockClear()
    getUserMedia.mockReset().mockResolvedValue(stream)
    Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia }, configurable: true })
    const element = document.createElement('video')
    element.play = async () => {}
    Object.defineProperty(element, 'readyState', { value: 4 })
    video.current = element
    detect.mockReset().mockReturnValue({ faceBlendshapes: [{ categories: [] }] })
  })
  afterEach(() => vi.useRealTimers())

  const mount = (send = vi.fn()) => {
    const host = document.createElement('div')
    const root = createRoot(host)
    const render = (on: boolean) => act(async () => root.render(<Probe on={on} send={send} />))
    return { host, root, render, send }
  }

  it('leaves the camera alone while off', async () => {
    const { render } = mount()
    await render(false)
    expect(getUserMedia).not.toHaveBeenCalled()
  })

  it('sends two numbers and releases the camera when switched off', async () => {
    const { render, send } = mount()
    await render(true)
    await settle()
    expect(send).toHaveBeenCalledWith({ type: 'face', valence: 0, arousal: 0 })
    await render(false)
    expect(stop).toHaveBeenCalled()
    expect(close).toHaveBeenCalled()
  })

  it('says when there is no face', async () => {
    detect.mockReturnValue({ faceBlendshapes: [] })
    const { host, render, send } = mount()
    await render(true)
    await settle()
    expect(host.textContent).toContain('No face')
    expect(send).not.toHaveBeenCalled()
  })

  it('says why when the camera is refused or the model is missing', async () => {
    getUserMedia.mockRejectedValue(new DOMException('no', 'NotAllowedError'))
    const first = mount()
    await first.render(true)
    await settle()
    expect(first.host.textContent).toContain('blocked')
    getUserMedia.mockResolvedValue(stream)
    failToLoad = true
    const second = mount()
    await second.render(true)
    await settle()
    expect(second.host.textContent).toContain('fetch_face.sh')
    expect(stop).toHaveBeenCalled()
  })
})
