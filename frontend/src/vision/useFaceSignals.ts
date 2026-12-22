import { useEffect, useRef, useState, type RefObject } from 'react'
import type { ClientMessage } from '../transport/events'
import { faceSignals } from './faceSignals'

const INTERVAL_MS = 500

/** While on, reads the camera twice a second and reports the two numbers. Returns a note to show, if any. */
export function useFaceSignals(
  enabled: boolean,
  video: RefObject<HTMLVideoElement | null>,
  send: (message: ClientMessage) => void,
): string | null {
  const [note, setNote] = useState<string | null>(null)
  const sender = useRef(send)
  sender.current = send

  useEffect(() => {
    if (!enabled) return
    let off = false
    let release = () => {}
    setNote('Starting the camera…')

    const start = async () => {
      let stream: MediaStream
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 240 } })
      } catch {
        if (!off) setNote('The camera is blocked or unavailable.')
        return
      }
      const stopCamera = () => stream.getTracks().forEach((track) => track.stop())
      if (off) return stopCamera()
      release = stopCamera
      try {
        const element = video.current!
        element.srcObject = stream
        await element.play()
        // Loaded only when the camera is first used; both files are served by this app.
        const { FaceLandmarker, FilesetResolver } = await import('@mediapipe/tasks-vision')
        const landmarker = await FaceLandmarker.createFromOptions(await FilesetResolver.forVisionTasks('/wasm'), {
          baseOptions: { modelAssetPath: '/models/face_landmarker.task' },
          runningMode: 'VIDEO',
          numFaces: 1,
          outputFaceBlendshapes: true,
        })
        if (off) return landmarker.close()
        const timer = setInterval(() => {
          if (element.readyState < 2) return
          const face = landmarker.detectForVideo(element, performance.now()).faceBlendshapes?.[0]
          setNote(face ? null : 'No face in view.')
          if (face) sender.current({ type: 'face', ...faceSignals(face.categories) })
        }, INTERVAL_MS)
        release = () => {
          clearInterval(timer)
          landmarker.close()
          stopCamera()
        }
        setNote(null)
      } catch {
        stopCamera()
        if (!off) setNote('Face tracking could not load. Run: bash scripts/fetch_face.sh')
      }
    }
    void start()

    return () => {
      off = true
      release()
      setNote(null)
    }
  }, [enabled, video])

  return note
}
