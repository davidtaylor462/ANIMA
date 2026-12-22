/** The five backdrops, all drawn here. Particles are a function of time, so a frame can be drawn anywhere. */
export const SIZE = 512

export type Scene = 'rain' | 'sunset' | 'stars' | 'confetti' | 'snow'

interface Look {
  title: string
  sky: [string, string]
  /** How her face takes it. */
  mood: { pleasure: number; arousal: number; dominance: number }
}

export const SCENES: Record<Scene, Look> = {
  rain: { title: 'Rain at the window', sky: ['#1b2838', '#3b5068'], mood: { pleasure: 0.2, arousal: -0.4, dominance: 0 } },
  sunset: { title: 'Sunset', sky: ['#3b1d60', '#ff9a5a'], mood: { pleasure: 0.6, arousal: -0.2, dominance: 0 } },
  stars: { title: 'Starry night', sky: ['#02030f', '#172554'], mood: { pleasure: 0.4, arousal: -0.3, dominance: 0 } },
  confetti: { title: 'Celebration', sky: ['#312e81', '#7e22ce'], mood: { pleasure: 0.9, arousal: 0.7, dominance: 0.2 } },
  snow: { title: 'Snow', sky: ['#334155', '#94a3b8'], mood: { pleasure: 0.5, arousal: 0, dominance: 0 } },
}

/** A steady pseudo-random number for particle i. */
const seeded = (i: number, k: number) => {
  const v = Math.sin(i * 127.1 + k * 311.7) * 43758.5453
  return v - Math.floor(v)
}
const fall = (i: number, t: number, speed: number) => ((seeded(i, 2) * SIZE + (t / 1000) * speed) % (SIZE + 40)) - 20

function dot(c: CanvasRenderingContext2D, x: number, y: number, r: number, colour: string) {
  c.beginPath()
  c.arc(x, y, r, 0, 2 * Math.PI)
  c.fillStyle = colour
  c.fill()
}

function streak(c: CanvasRenderingContext2D, x: number, y: number, dx: number, dy: number, colour: string, width: number) {
  c.beginPath()
  c.moveTo(x, y)
  c.lineTo(x + dx, y + dy)
  c.strokeStyle = colour
  c.lineWidth = width
  c.stroke()
}

/** Behind her. */
export function drawBack(c: CanvasRenderingContext2D, scene: Scene, t: number): void {
  const [top, bottom] = SCENES[scene].sky
  const sky = c.createLinearGradient(0, 0, 0, SIZE)
  sky.addColorStop(0, top)
  sky.addColorStop(1, bottom)
  c.fillStyle = sky
  c.fillRect(0, 0, SIZE, SIZE)

  if (scene === 'sunset') {
    const y = 250 + (t / 6000) * 70
    dot(c, 390, y, 74, 'rgba(255,190,120,0.35)')
    dot(c, 390, y, 52, '#ffd27a')
    c.fillStyle = '#2a1442'
    c.fillRect(0, 400, SIZE, SIZE - 400)
    for (let i = 0; i < 14; i++) streak(c, 340 + seeded(i, 1) * 80, 404 + i * 7, 30, 0, 'rgba(255,200,130,0.5)', 2)
  }
  if (scene === 'stars') {
    for (let i = 0; i < 90; i++) {
      const glow = 0.4 + 0.6 * Math.abs(Math.sin(t / 700 + seeded(i, 3) * 6))
      dot(c, seeded(i, 1) * SIZE, seeded(i, 2) * SIZE * 0.8, 1 + seeded(i, 4) * 1.6, `rgba(255,255,255,${glow})`)
    }
    dot(c, 96, 96, 34, '#fef3c7')
    dot(c, 110, 88, 30, top)
  }
  if (scene === 'rain') {
    for (let i = 0; i < 70; i++) streak(c, seeded(i, 1) * SIZE, fall(i, t, 560), -5, 20, 'rgba(180,210,255,0.35)', 2)
  }
}

/** In front of her: what falls past, the window frame, and the caption. */
export function drawFront(c: CanvasRenderingContext2D, scene: Scene, t: number, caption: string): void {
  if (scene === 'rain') {
    for (let i = 0; i < 26; i++) dot(c, seeded(i, 5) * SIZE, fall(i + 100, t, 40), 2 + seeded(i, 6) * 3, 'rgba(200,225,255,0.45)')
    c.fillStyle = '#0f172a'
    for (const [x, y, w, h] of [[0, 0, SIZE, 14], [0, 0, 14, SIZE], [SIZE - 14, 0, 14, SIZE]]) {
      c.fillRect(x, y, w, h)
    }
  }
  if (scene === 'snow') {
    for (let i = 0; i < 80; i++) {
      const sway = Math.sin(t / 900 + i) * 12
      dot(c, seeded(i, 1) * SIZE + sway, fall(i, t, 30 + seeded(i, 3) * 40), 1.5 + seeded(i, 4) * 3, 'rgba(255,255,255,0.85)')
    }
  }
  if (scene === 'confetti') {
    const colours = ['#f472b6', '#facc15', '#22d3ee', '#4ade80', '#fb923c']
    for (let i = 0; i < 90; i++) {
      const turn = t / 160 + i
      streak(c, seeded(i, 1) * SIZE, fall(i, t, 90 + seeded(i, 3) * 90), Math.cos(turn) * 9, Math.sin(turn) * 9, colours[i % 5], 5)
    }
  }

  c.font = '600 24px system-ui, sans-serif'
  const lines = wrap(caption, (text) => c.measureText(text).width, SIZE - 60)
  const height = lines.length * 30 + 20
  c.fillStyle = 'rgba(2,6,23,0.62)'
  c.fillRect(0, SIZE - height, SIZE, height)
  c.fillStyle = '#f8fafc'
  c.textAlign = 'center'
  lines.forEach((line, i) => c.fillText(line, SIZE / 2, SIZE - height + 32 + i * 30))
}

/** Breaks between words, and inside one that alone is too wide. At most three lines. */
export function wrap(text: string, measure: (text: string) => number, width: number): string[] {
  const lines: string[] = []
  let line = ''
  for (let word of text.split(' ')) {
    if (line && measure(`${line} ${word}`) <= width) {
      line = `${line} ${word}`
      continue
    }
    if (line) lines.push(line)
    while (word.length > 1 && measure(word) > width) {
      let cut = word.length - 1
      while (cut > 1 && measure(word.slice(0, cut)) > width) cut--
      lines.push(word.slice(0, cut))
      word = word.slice(cut)
    }
    line = word
  }
  if (line) lines.push(line)
  return lines.slice(0, 3)
}
