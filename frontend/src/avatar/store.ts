import type { Box, Rig } from './rig'

const KEY = 'anima.character'
const MAX_SIDE = 2048

export interface Stored {
  image: string // a data URL
  rig: Rig
}

type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'> | null

/** The browser's storage, or null where it is blocked. */
export function browserStorage(): Store {
  try {
    return typeof window === 'undefined' ? null : window.localStorage
  } catch {
    return null
  }
}

function sound(rig: Rig): boolean {
  const numbers = (...values: unknown[]) => values.every((v) => typeof v === 'number' && Number.isFinite(v))
  const box = (b: Box) => numbers(b.x0, b.x1, b.y0, b.y1)
  return (
    numbers(rig.width, rig.height, rig.chin, rig.face.x0, rig.face.x1, rig.mouth.x0, rig.mouth.x1, rig.mouth.y) &&
    rig.width > 0 && rig.width <= MAX_SIDE && rig.height > 0 && rig.height <= MAX_SIDE &&
    rig.mouth.x1 > rig.mouth.x0 &&
    rig.eyes.length === 2 && rig.eyes.every(box) &&
    rig.brows.length === 2 && numbers(...rig.brows)
  )
}

export function loadCharacter(storage: Store): Stored | null {
  try {
    const { image, rig } = JSON.parse(storage?.getItem(KEY) ?? '') as Stored
    return image.startsWith('data:image/') && sound(rig) ? { image, rig } : null
  } catch {
    return null // missing, damaged, or from an older version
  }
}

export function saveCharacter(storage: Store, image: string, rig: Rig): boolean {
  if (!storage) return false
  try {
    storage.setItem(KEY, JSON.stringify({ image, rig }))
    return true
  } catch {
    return false
  }
}

export function removeCharacter(storage: Store): void {
  try {
    storage?.removeItem(KEY)
  } catch {
    // Nothing to do: it cannot be read either.
  }
}
