import type { Box, Pose, Rig } from './rig'

/**
 * A grid over the picture whose rows follow the face: brows, upper lid, lower lid, mouth and chin.
 * Moving those lines moves the face. The grid is split along the mouth so that it can open.
 */
export interface Mesh {
  rig: Rig
  rest: Float32Array // x, y per vertex
  uv: Float32Array
  triangles: Uint16Array
  gap: Uint16Array // the inside of the mouth
  columns: number[][] // vertex indices per column, top to bottom
}

const ROWS = [3, 3, 4, 4, 4, 3] // per band: above brows, brow, eye, cheek, jaw, below chin
const MOUTH_BAND = 4 // the first band below the split

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v))
const bump = (d: number) => Math.exp(-d * d)

function columnsFor(rig: Rig): number[] {
  const marks: number[] = []
  const spread = (from: number, to: number, n: number) => {
    for (let i = 0; i <= n; i++) marks.push(from + ((to - from) * i) / n)
  }
  // Features first, so that their edges and centres survive the thinning below.
  spread(rig.mouth.x0, rig.mouth.x1, 12)
  for (const eye of rig.eyes) spread(eye.x0, eye.x1, 8)
  spread(rig.face.x0, rig.face.x1, 12)
  spread(0, rig.width, 24)
  const kept: number[] = []
  for (const x of marks) {
    if (x >= 0 && x <= rig.width && kept.every((k) => Math.abs(k - x) >= 3)) kept.push(x)
  }
  return kept.sort((a, b) => a - b)
}

/** 0 at an eye's corners and outside it, 1 at its centre. */
function inEye(eye: Box, x: number): number {
  const u = (2 * x - eye.x0 - eye.x1) / (eye.x1 - eye.x0)
  return Math.max(0, 1 - u * u)
}

/** Blends the left and right values across the gap between the eyes. */
function side(rig: Rig, x: number, left: number, right: number): number {
  const [a, b] = rig.eyes
  const t = clamp((x - a.x1) / Math.max(1, b.x0 - a.x1), 0, 1)
  return left + (right - left) * t
}

/** The key lines of one column, top to bottom; the mouth appears twice, upper and lower lip. */
function lines(rig: Rig, x: number, pose: Pose): number[] {
  const { mouth, height } = rig
  const unit = mouth.x1 - mouth.x0
  const [a, b] = rig.eyes
  const open = side(rig, x, inEye(a, x), inEye(b, x))
  const centre = side(rig, x, (a.y0 + a.y1) / 2, (b.y0 + b.y1) / 2)
  const half = side(rig, x, (a.y1 - a.y0) / 2, (b.y1 - b.y0) / 2) * Math.sqrt(open)
  const top = centre - half
  const bottom = centre + half
  const closing = clamp(Math.max(pose.blink, pose.lid * 0.35), 0, 1)

  const nose = (rig.face.x0 + rig.face.x1) / 2
  const inner = bump((x - nose) / (0.3 * unit))
  const onFace = bump((x - nose) / (0.55 * (rig.face.x1 - rig.face.x0)))
  const brow = side(rig, x, rig.brows[0], rig.brows[1])
  const browMove = (-0.09 * pose.browRaise - 0.11 * pose.browTilt * inner) * unit * onFace

  const u = (2 * x - mouth.x0 - mouth.x1) / unit
  const lips = Math.max(0, 1 - u * u) // nothing at the corners
  const corners = bump((Math.abs(x - (mouth.x0 + mouth.x1) / 2) - unit / 2) / (0.3 * unit))
  const smile = -0.15 * pose.smile * unit * corners
  const drop = Math.min(0.34 * unit, 0.6 * (rig.chin - mouth.y)) * clamp(pose.open, 0, 1)
  const jaw = 0.6 * drop * bump((x - nose) / (0.6 * unit))

  const posed = [
    0,
    brow + browMove,
    top + (bottom - top) * closing,
    bottom,
    mouth.y - 0.04 * drop * lips + smile,
    mouth.y + drop * lips + smile,
    rig.chin + jaw,
    height,
  ]
  for (let i = 1; i < posed.length - 1; i++) posed[i] = clamp(posed[i], posed[i - 1], height)
  return posed
}

/** Which two key lines bound each band. Index 4 to 5 is the mouth opening, not a band. */
const BANDS: [number, number][] = [[0, 1], [1, 2], [2, 3], [3, 4], [5, 6], [6, 7]]

export function buildMesh(rig: Rig): Mesh {
  const xs = columnsFor(rig)
  const neutral: Pose = { open: 0, wide: 0, smile: 0, blink: 0, lid: 0, browRaise: 0, browTilt: 0, gaze: 0, dx: 0, dy: 0, roll: 0 }
  const rest: number[] = []
  const triangles: number[] = []
  const columns: number[][] = xs.map(() => [])
  const firstRow: number[][] = []
  const lastRow: number[][] = []
  for (const [band, [from, to]] of BANDS.entries()) {
    const at: number[][] = xs.map((x, c) => {
      const key = lines(rig, x, neutral)
      return Array.from({ length: ROWS[band] + 1 }, (_, r) => {
        const index = rest.length / 2
        rest.push(x, key[from] + ((key[to] - key[from]) * r) / ROWS[band])
        columns[c].push(index)
        return index
      })
    })
    firstRow[band] = at.map((col) => col[0])
    lastRow[band] = at.map((col) => col[col.length - 1])
    for (let c = 0; c + 1 < xs.length; c++) {
      for (let r = 0; r < ROWS[band]; r++) {
        triangles.push(at[c][r], at[c + 1][r], at[c][r + 1], at[c + 1][r], at[c + 1][r + 1], at[c][r + 1])
      }
    }
  }
  const gap: number[] = []
  const upper = lastRow[MOUTH_BAND - 1]
  const lower = firstRow[MOUTH_BAND]
  for (let c = 0; c + 1 < xs.length; c++) {
    if (xs[c] >= rig.mouth.x0 - 1 && xs[c + 1] <= rig.mouth.x1 + 1) {
      gap.push(upper[c], upper[c + 1], lower[c], upper[c + 1], lower[c + 1], lower[c])
    }
  }
  const uv = rest.map((v, i) => v / (i % 2 === 0 ? rig.width : rig.height))
  return {
    rig,
    rest: Float32Array.from(rest),
    uv: Float32Array.from(uv),
    triangles: Uint16Array.from(triangles),
    gap: Uint16Array.from(gap),
    columns,
  }
}

export function deform(mesh: Mesh, pose: Pose, out = new Float32Array(mesh.rest.length)): Float32Array {
  const { rig } = mesh
  const { mouth } = rig
  const unit = mouth.x1 - mouth.x0
  const mouthX = (mouth.x0 + mouth.x1) / 2
  const pivotX = (rig.face.x0 + rig.face.x1) / 2
  // Where the head's movement fades out, long enough that nothing can overtake what is below it.
  const fade = Math.max(rig.height - rig.chin, 0.5 * unit)
  const sin = Math.sin(pose.roll)
  const cos = Math.cos(pose.roll)
  for (const column of mesh.columns) {
    const x = mesh.rest[2 * column[0]]
    const key = lines(rig, x, pose)
    let k = 0
    for (const [band, [from, to]] of BANDS.entries()) {
      for (let r = 0; r <= ROWS[band]; r++, k++) {
        const i = column[k]
        const t = r / ROWS[band]
        const restY = mesh.rest[2 * i + 1]
        let px = x
        let py = key[from] + (key[to] - key[from]) * t
        // Corners out for a spread sound, in for a round one.
        px += 0.06 * pose.wide * (x - mouthX) * bump((x - mouthX) / (0.6 * unit)) * bump((restY - mouth.y) / (0.3 * unit))
        if (band === 2) {
          const [a, b] = rig.eyes
          px += 0.09 * pose.gaze * (a.x1 - a.x0) * Math.sin(Math.PI * t) * side(rig, x, inEye(a, x), inEye(b, x))
        }
        // The head moves as one; what is below the chin follows less, down to nothing at the edge.
        const weight = clamp((rig.height - py) / fade, 0, 1)
        const rx = px - pivotX
        const ry = py - rig.chin
        out[2 * i] = px + weight * (rx * cos - ry * sin - rx + pose.dx * unit)
        out[2 * i + 1] = py + weight * (rx * sin + ry * cos - ry + pose.dy * unit)
      }
    }
  }
  return out
}
