import { useEffect, useState } from 'react'
import type { Character } from './renderer'
import type { Stored } from './store'

/** The stored picture, decoded. Null while there is none, or until it is ready. */
export function useCharacter(stored: Stored | null): Character | null {
  const [character, setCharacter] = useState<Character | null>(null)
  useEffect(() => {
    setCharacter(null)
    if (!stored) return
    let off = false
    const picture = new Image()
    picture.onload = () => {
      if (!off) setCharacter({ picture, rig: stored.rig })
    }
    picture.src = stored.image
    return () => {
      off = true
    }
  }, [stored])
  return character
}
