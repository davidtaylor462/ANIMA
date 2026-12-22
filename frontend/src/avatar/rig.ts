/** A face's features in picture pixels, and how it is posed. "Left" means left in the picture. */
export interface Box {
  x0: number
  x1: number
  y0: number
  y1: number
}

export interface Rig {
  width: number
  height: number
  eyes: [Box, Box]
  brows: [number, number]
  mouth: { x0: number; x1: number; y: number }
  chin: number
  face: { x0: number; x1: number }
}

export interface Pose {
  open: number // 0..1
  wide: number // -1 rounded .. 1 spread
  smile: number // -1 down .. 1 up
  blink: number // 0..1
  lid: number // 0..1, heavy eyelids
  browRaise: number // -1..1
  browTilt: number // 1: inner ends up
  gaze: number // -1..1
  dx: number // head movement, in mouth widths
  dy: number
  roll: number // radians
}

export const NEUTRAL: Pose = {
  open: 0, wide: 0, smile: 0, blink: 0, lid: 0, browRaise: 0, browTilt: 0, gaze: 0, dx: 0, dy: 0, roll: 0,
}
