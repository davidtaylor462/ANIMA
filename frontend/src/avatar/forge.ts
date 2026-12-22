/** Character Forge: a portrait becomes a picture and a rig, entirely in the browser. */
import type { FaceLandmarker } from '@mediapipe/tasks-vision'
import { judge, maskKeepsFace, rigFromFace, uprightCrop, type Face } from './portrait'
import type { Rig } from './rig'
import type { Stored } from './store'

const MAX_BYTES = 15 * 1024 * 1024
const MAX_SOURCE = 1600
const SIZE = 768

export interface Forged extends Stored {
  /** True when the background could not be removed. */
  framed: boolean
}

function canvas(width: number, height: number) {
  const element = document.createElement('canvas')
  element.width = width
  element.height = height
  return { element, context: element.getContext('2d')! }
}

function detect(landmarker: FaceLandmarker, picture: HTMLCanvasElement): Face[] {
  const found = landmarker.detect(picture)
  return found.faceLandmarks.map((landmarks, i) => ({ landmarks, blendshapes: found.faceBlendshapes[i]?.categories ?? [] }))
}

async function read(file: File): Promise<HTMLCanvasElement> {
  if (!['image/jpeg', 'image/png'].includes(file.type)) throw new Error('Choose a JPEG or PNG picture.')
  if (file.size > MAX_BYTES) throw new Error('That picture is over 15 MB.')
  let bitmap: ImageBitmap
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' }) // phone photos arrive sideways
  } catch {
    throw new Error('That file could not be read as a picture.')
  }
  const scale = Math.min(1, MAX_SOURCE / Math.max(bitmap.width, bitmap.height))
  const out = canvas(Math.round(bitmap.width * scale), Math.round(bitmap.height * scale))
  out.context.drawImage(bitmap, 0, 0, out.element.width, out.element.height)
  bitmap.close()
  return out.element
}

/** Makes what is not the person transparent. False if that could not be done well. */
async function cutOut(target: ReturnType<typeof canvas>, rig: Rig, vision: typeof import('@mediapipe/tasks-vision')) {
  try {
    const segmenter = await vision.ImageSegmenter.createFromOptions(await vision.FilesetResolver.forVisionTasks('/wasm'), {
      baseOptions: { modelAssetPath: '/models/selfie_segmenter.tflite' },
      runningMode: 'IMAGE',
      outputConfidenceMasks: true,
      outputCategoryMask: false,
    })
    try {
      const result = segmenter.segment(target.element)
      const mask = result.confidenceMasks!.at(-1)!
      const person = mask.getAsFloat32Array()
      if (!maskKeepsFace(person, mask.width, mask.height, rig)) return false
      const alpha = canvas(mask.width, mask.height)
      const pixels = alpha.context.createImageData(mask.width, mask.height)
      person.forEach((v, i) => {
        pixels.data[4 * i + 3] = 255 * Math.max(0, Math.min(1, (v - 0.1) / 0.4)) // a soft edge, leaning towards keeping hair
      })
      alpha.context.putImageData(pixels, 0, 0)
      target.context.globalCompositeOperation = 'destination-in'
      target.context.drawImage(alpha.element, 0, 0, SIZE, SIZE)
      result.close()
      return true
    } finally {
      segmenter.close()
    }
  } catch (error) {
    console.warn('background removal unavailable', error)
    return false
  }
}

function frame(target: ReturnType<typeof canvas>) {
  const mask = canvas(SIZE, SIZE)
  mask.context.filter = 'blur(18px)'
  mask.context.beginPath()
  mask.context.ellipse(SIZE / 2, SIZE / 2, SIZE * 0.4, SIZE * 0.47, 0, 0, 2 * Math.PI)
  mask.context.fill()
  target.context.globalCompositeOperation = 'destination-in'
  target.context.drawImage(mask.element, 0, 0)
}

/** Rejects with a reason fit to show the user. */
export async function forge(file: File): Promise<Forged> {
  const source = await read(file)
  let vision: typeof import('@mediapipe/tasks-vision')
  let landmarker: FaceLandmarker
  try {
    vision = await import('@mediapipe/tasks-vision')
    landmarker = await vision.FaceLandmarker.createFromOptions(await vision.FilesetResolver.forVisionTasks('/wasm'), {
      baseOptions: { modelAssetPath: '/models/face_landmarker.task' },
      runningMode: 'IMAGE',
      numFaces: 2,
      outputFaceBlendshapes: true,
    })
  } catch {
    throw new Error('Face tracking could not load. Run: bash scripts/fetch_face.sh')
  }
  try {
    const faces = detect(landmarker, source)
    const verdict = judge(faces, source.width, source.height)
    if (!verdict.ok) throw new Error(verdict.reason)

    const crop = uprightCrop(faces[0].landmarks, source.width, source.height)
    const out = canvas(SIZE, SIZE)
    out.context.translate(SIZE / 2, SIZE / 2)
    out.context.scale(SIZE / crop.size, SIZE / crop.size)
    out.context.rotate(-crop.angle)
    out.context.translate(-crop.cx, -crop.cy)
    out.context.drawImage(source, 0, 0)
    out.context.resetTransform()

    const [face] = detect(landmarker, out.element) // the features, where they now are
    if (!face) throw new Error('The face was lost while cropping. Try a clearer picture.')
    const rig = rigFromFace(face.landmarks, SIZE, SIZE)
    const framed = !(await cutOut(out, rig, vision))
    if (framed) frame(out)
    return { image: out.element.toDataURL('image/webp', 0.92), rig, framed }
  } finally {
    landmarker.close()
  }
}
