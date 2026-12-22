import { useState } from 'react'
import { forge, type Forged } from '../avatar/forge'
import { useCharacter } from '../avatar/useCharacter'
import { Avatar } from './Avatar'

interface Props {
  /** A custom face is in use. */
  custom: boolean
  /** False when it could not be kept for next time. */
  onUse(made: Forged): boolean
  onRemove(): void
}

export function CharacterForge({ custom, onUse, onRemove }: Props) {
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState<string | null>(null)
  const [made, setMade] = useState<Forged | null>(null)
  const preview = useCharacter(made)

  const upload = async (input: HTMLInputElement) => {
    const file = input.files?.[0]
    input.value = '' // so the same file can be tried again
    if (!file) return
    setBusy(true)
    setNote(null)
    setMade(null)
    try {
      setMade(await forge(file))
    } catch (error) {
      setNote(error instanceof Error ? error.message : 'That picture could not be used.')
    } finally {
      setBusy(false)
    }
  }

  const use = () => {
    if (!made) return
    setNote(onUse(made) ? null : 'This browser would not store it: it lasts until you reload.')
    setMade(null)
  }

  return (
    <section className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <p className="text-xs text-slate-500">Character Forge</p>
      <label className="flex items-start gap-2 text-xs">
        <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        The picture is of me, or of an invented character.
      </label>
      <input
        type="file"
        accept="image/jpeg,image/png"
        aria-label="Portrait"
        disabled={!consent || busy}
        onChange={(e) => void upload(e.target)}
        className="w-full text-xs disabled:opacity-50"
      />
      <p className="text-xs text-slate-500">Front-facing, eyes open, mouth closed. It never leaves your browser.</p>
      {busy && <p className="text-xs">Building the face…</p>}
      {note && <p className="text-xs text-amber-300">{note}</p>}
      {made && preview && (
        <div className="space-y-2">
          <Avatar character={preview} mood={null} status="listening" decision={null} />
          {made.framed && <p className="text-xs text-slate-500">The background could not be removed.</p>}
          <div className="flex gap-3 text-sm">
            <button className="text-cyan-300 hover:underline" onClick={use}>
              Use this face
            </button>
            <button className="text-slate-400 hover:underline" onClick={() => setMade(null)}>
              Discard
            </button>
          </div>
        </div>
      )}
      {custom && (
        <button className="text-xs text-red-300 hover:underline" onClick={onRemove}>
          Use the default face
        </button>
      )}
    </section>
  )
}
