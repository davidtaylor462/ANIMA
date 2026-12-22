import type { Character } from './renderer'
import type { Rig } from './rig'

/** Anima's own face: an original drawing made for this project. */
export const DEFAULT_RIG: Rig = {
  width: 768,
  height: 768,
  eyes: [{ x0: 262, x1: 338, y0: 344, y1: 386 }, { x0: 430, x1: 506, y0: 344, y1: 386 }],
  brows: [312, 312],
  mouth: { x0: 334, x1: 434, y: 492 },
  chin: 580,
  face: { x0: 214, x1: 554 },
}

export function defaultCharacter(): Character {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 768
  const c = canvas.getContext('2d')
  if (c) draw(c)
  return { picture: canvas, rig: DEFAULT_RIG }
}

function draw(c: CanvasRenderingContext2D): void {
  const fill = (colour: string | CanvasGradient, path: () => void) => {
    c.beginPath()
    path()
    c.fillStyle = colour
    c.fill()
  }
  const line = (colour: string, width: number, path: () => void) => {
    c.beginPath()
    path()
    c.strokeStyle = colour
    c.lineWidth = width
    c.lineCap = 'round'
    c.stroke()
  }
  const shade = (y0: number, y1: number, from: string, to: string) => {
    const g = c.createLinearGradient(0, y0, 0, y1)
    g.addColorStop(0, from)
    g.addColorStop(1, to)
    return g
  }

  // Hair behind the head.
  fill(shade(120, 640, '#1f6f78', '#12434f'), () => {
    c.moveTo(170, 620)
    c.bezierCurveTo(120, 420, 150, 130, 384, 118)
    c.bezierCurveTo(618, 130, 648, 420, 598, 620)
    c.bezierCurveTo(540, 660, 228, 660, 170, 620)
  })
  // Neck and shoulders, with a high collar.
  fill(shade(540, 660, '#e8b596', '#d99f82'), () => c.roundRect(336, 520, 96, 150, 30))
  fill(shade(620, 768, '#2b3a67', '#1a2444'), () => {
    c.moveTo(130, 768)
    c.bezierCurveTo(160, 650, 280, 630, 332, 622)
    c.quadraticCurveTo(384, 668, 436, 622)
    c.bezierCurveTo(488, 630, 608, 650, 638, 768)
  })
  line('#67e8f9', 6, () => {
    c.moveTo(332, 624)
    c.quadraticCurveTo(384, 670, 436, 624)
  })
  // Face.
  fill(shade(200, 580, '#f7cdb0', '#eab495'), () => {
    c.moveTo(214, 340)
    c.bezierCurveTo(214, 190, 554, 190, 554, 340)
    c.bezierCurveTo(554, 480, 470, 580, 384, 580)
    c.bezierCurveTo(298, 580, 214, 480, 214, 340)
  })
  for (const x of [270, 498]) fill('rgba(226,120,110,0.22)', () => c.ellipse(x, 440, 34, 20, 0, 0, 7))
  // Fringe, swept to one side.
  fill(shade(130, 320, '#2a8a92', '#17606a'), () => {
    c.moveTo(196, 390)
    c.bezierCurveTo(170, 190, 300, 126, 400, 132)
    c.bezierCurveTo(540, 140, 600, 240, 578, 392)
    c.bezierCurveTo(548, 300, 520, 262, 470, 236)
    c.bezierCurveTo(410, 292, 300, 300, 244, 292)
    c.bezierCurveTo(222, 318, 206, 348, 196, 390)
  })
  // Brows.
  for (const [x, lean] of [[300, -1], [468, 1]] as const) {
    line('#14505a', 11, () => {
      c.moveTo(x - 36, 314 + lean * 3)
      c.quadraticCurveTo(x, 298, x + 36, 314 - lean * 3)
    })
  }
  // Eyes: almond whites, amber irises.
  for (const eye of DEFAULT_RIG.eyes) {
    const x = (eye.x0 + eye.x1) / 2
    const y = (eye.y0 + eye.y1) / 2
    const almond = () => {
      c.moveTo(eye.x0, y)
      c.quadraticCurveTo(x, eye.y0 - 18, eye.x1, y)
      c.quadraticCurveTo(x, eye.y1 + 18, eye.x0, y)
    }
    c.save()
    fill('#fdf6f0', almond)
    c.clip()
    fill('#c8811f', () => c.arc(x, y, 20, 0, 7))
    fill('#2a1606', () => c.arc(x, y, 9, 0, 7))
    fill('#ffffff', () => c.arc(x + 7, y - 7, 5, 0, 7))
    c.restore()
    line('#3a2218', 7, () => {
      c.moveTo(eye.x0 - 3, y)
      c.quadraticCurveTo(x, eye.y0 - 20, eye.x1 + 3, y)
    })
  }
  // Nose.
  line('#c98a6c', 6, () => {
    c.moveTo(382, 420)
    c.quadraticCurveTo(398, 446, 376, 450)
  })
  // Mouth: closed, its parting on the rig's mouth line.
  const { x0, x1, y } = DEFAULT_RIG.mouth
  fill('#c65f66', () => {
    c.moveTo(x0, y)
    c.bezierCurveTo(354, y - 16, 372, y - 16, 384, y - 9)
    c.bezierCurveTo(396, y - 16, 414, y - 16, x1, y)
    c.bezierCurveTo(414, y + 24, 354, y + 24, x0, y)
  })
  line('#8e3742', 4, () => {
    c.moveTo(x0, y)
    c.lineTo(x1, y)
  })
}
