import type { Box, Rig } from './rig'

/** One detected face, as MediaPipe's face landmarker reports it: points from 0 to 1. */
export interface Face {
  landmarks: { x: number; y: number }[]
  blendshapes: { categoryName: string; score: number }[]
}

type Point = { x: number; y: number }

function points(landmarks: Face['landmarks'], width: number, height: number) {
  const at = (i: number): Point => ({ x: landmarks[i].x * width, y: landmarks[i].y * height })
  const mean = (a: Point, b: Point) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 })
  const left = mean(at(33), at(133))
  const right = mean(at(362), at(263))
  const angle = Math.atan2(right.y - left.y, right.x - left.x)
  const faceWidth = Math.hypot(at(454).x - at(234).x, at(454).y - at(234).y)
  return { at, mean, eyes: mean(left, right), angle, faceWidth }
}

export function judge(faces: Face[], width: number, height: number): { ok: true } | { ok: false; reason: string } {
  const no = (reason: string) => ({ ok: false as const, reason })
  if (faces.length === 0) return no('No face was found. Use a clear, front-facing picture.')
  if (faces.length > 1) return no('There is more than one face. Use a picture of one.')
  const [face] = faces
  const { at, eyes, angle, faceWidth } = points(face.landmarks, width, height)
  if (faceWidth < Math.max(128, 0.2 * width)) return no('The face is too small. Crop closer or use a larger picture.')
  // How far the nose sits to one side of the eyes, along the line of the eyes.
  const nose = at(1)
  const aside = (nose.x - eyes.x) * Math.cos(angle) + (nose.y - eyes.y) * Math.sin(angle)
  if (Math.abs(aside) > 0.12 * faceWidth) return no('The head is turned. Use a picture facing the camera.')
  const score = (name: string) => face.blendshapes.find((b) => b.categoryName === name)?.score ?? 0
  if (Math.max(score('eyeBlinkLeft'), score('eyeBlinkRight')) > 0.5) return no('The eyes look closed. Use open eyes.')
  if (score('jawOpen') > 0.35) return no('The mouth is wide open. Use a picture with it closed.')
  return { ok: true }
}

export function rigFromFace(landmarks: Face['landmarks'], width: number, height: number): Rig {
  const { at } = points(landmarks, width, height)
  const px = (v: number) => Math.round(v * 10) / 10
  const eye = (a: number, b: number, top: number, bottom: number): Box => {
    const x0 = px(Math.min(at(a).x, at(b).x))
    const x1 = px(Math.max(at(a).x, at(b).x))
    const middle = (at(top).y + at(bottom).y) / 2
    // A narrow eye still needs a lid with somewhere to travel.
    const half = Math.max((at(bottom).y - at(top).y) / 2, 0.1 * (x1 - x0))
    return { x0, x1, y0: px(middle - half), y1: px(middle + half) }
  }
  return {
    width,
    height,
    eyes: [eye(33, 133, 159, 145), eye(362, 263, 386, 374)],
    brows: [px(at(105).y), px(at(334).y)],
    mouth: { x0: px(at(61).x), x1: px(at(291).x), y: px((at(13).y + at(14).y) / 2) },
    chin: px(at(152).y),
    face: { x0: px(at(234).x), x1: px(at(454).x) },
  }
}

/** The square to cut out: centred on the face, turned so that the eyes are level. */
export function uprightCrop(landmarks: Face['landmarks'], width: number, height: number) {
  const { at, mean, eyes, angle, faceWidth } = points(landmarks, width, height)
  const size = 2.25 * faceWidth
  const middle = mean(eyes, at(152))
  return {
    angle,
    cx: middle.x + Math.sin(angle) * 0.1 * size,
    cy: middle.y - Math.cos(angle) * 0.1 * size,
    size,
  }
}

/**
 * Whether a background mask can be trusted: it removes something but not everything, and leaves the
 * face whole. Checked round each eye, the mouth, the cheeks and the chin, so that one hole is enough.
 */
export function maskKeepsFace(person: Float32Array, width: number, height: number, rig: Rig): boolean {
  const kept = (x0: number, x1: number, y0: number, y1: number) => {
    let inside = 0
    let total = 0
    for (let row = Math.floor((y0 / rig.height) * height); row <= Math.floor((y1 / rig.height) * height); row++) {
      for (let col = Math.floor((x0 / rig.width) * width); col <= Math.floor((x1 / rig.width) * width); col++) {
        if (row < 0 || row >= height || col < 0 || col >= width) continue
        total++
        if (person[row * width + col] > 0.5) inside++
      }
    }
    return total ? inside / total : 0
  }
  const covered = person.reduce((n, v) => n + (v > 0.5 ? 1 : 0), 0) / person.length
  if (covered < 0.05 || covered > 0.98) return false

  const { eyes, mouth, chin, face } = rig
  const lift = eyes[0].y1 - eyes[0].y0
  const middle = (face.x0 + face.x1) / 2
  const quarter = (face.x1 - face.x0) / 4
  return [
    ...eyes.map((e) => [e.x0, e.x1, e.y0 - lift, e.y1 + lift]),
    [mouth.x0, mouth.x1, mouth.y - lift, mouth.y + lift],
    // Cheeks, inset from the face's edge.
    [face.x0 + quarter / 3, face.x0 + quarter, eyes[0].y1 + lift, mouth.y],
    [face.x1 - quarter, face.x1 - quarter / 3, eyes[1].y1 + lift, mouth.y],
    [middle - quarter / 2, middle + quarter / 2, mouth.y + lift, chin - lift / 2],
  ].every(([x0, x1, y0, y1]) => kept(x0, x1, y0, y1) > 0.9)
}
