import { describe, expect, it } from 'vitest'
import { DEFAULT_RIG } from './defaultCharacter'
import { loadCharacter, removeCharacter, saveCharacter } from './store'

function storage(full = false) {
  const items = new Map<string, string>()
  return {
    items,
    getItem: (k: string) => items.get(k) ?? null,
    setItem: (k: string, v: string) => {
      if (full) throw new DOMException('full', 'QuotaExceededError')
      items.set(k, v)
    },
    removeItem: (k: string) => void items.delete(k),
  }
}

describe('stored character', () => {
  const image = 'data:image/webp;base64,AAAA'

  it('is kept and removed', () => {
    const s = storage()
    expect(saveCharacter(s, image, DEFAULT_RIG)).toBe(true)
    expect(loadCharacter(s)).toEqual({ image, rig: DEFAULT_RIG })
    removeCharacter(s)
    expect(loadCharacter(s)).toBeNull()
  })

  it('is ignored when damaged', () => {
    const bad = [
      'not json', '{}', JSON.stringify({ image: 'http://elsewhere/x.png', rig: DEFAULT_RIG }),
      JSON.stringify({ image, rig: { ...DEFAULT_RIG, eyes: [] } }),
      JSON.stringify({ image, rig: { ...DEFAULT_RIG, chin: null } }),
      JSON.stringify({ image, rig: { ...DEFAULT_RIG, width: 100000 } }),
    ]
    for (const text of bad) {
      const s = storage()
      s.items.set('anima.character', text)
      expect(loadCharacter(s)).toBeNull()
    }
  })

  it('reports a full or blocked store', () => {
    expect(saveCharacter(storage(true), image, DEFAULT_RIG)).toBe(false)
    expect(saveCharacter(null, image, DEFAULT_RIG)).toBe(false)
    expect(loadCharacter(null)).toBeNull()
  })
})
