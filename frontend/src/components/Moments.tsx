import { useEffect, useRef, useState } from 'react'
import { defaultCharacter } from '../avatar/defaultCharacter'
import type { Character } from '../avatar/renderer'
import { canRecord, record } from '../moments/record'
import { SCENES } from '../moments/scenes'
import type { Moment } from '../state/session'

interface Props {
  moments: Moment[]
  /** Absent: Anima's own face. */
  character: Character | null
  onRemove(id: number): void
}

function Card({ moment, character, onRemove }: { moment: Moment } & Omit<Props, 'moments'>) {
  const [video, setVideo] = useState<{ url: string; file: string } | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const face = useRef(character) // the face she had when she sent it
  const clip = useRef<Promise<Blob> | null>(null)
  const shown = useRef(true) // false once the card is removed or pushed out

  useEffect(() => {
    shown.current = true
    return () => {
      shown.current = false
    }
  }, [])

  useEffect(() => {
    let off = false
    let made: string | null = null
    if (!canRecord()) {
      setFailed('This browser cannot record clips.')
      return
    }
    // Kept in a ref so that a development remount does not record twice.
    clip.current ??= record(face.current ?? defaultCharacter(), moment.scene, moment.caption, () => shown.current)
    clip.current.then(
      (blob) => {
        if (off) return
        made = URL.createObjectURL(blob)
        const extension = blob.type.startsWith('video/mp4') ? 'mp4' : 'webm'
        setVideo({ url: made, file: `anima-${moment.scene}-${moment.id}.${extension}` })
      },
      () => {
        if (!off) setFailed('The clip could not be recorded.')
      },
    )
    return () => {
      off = true
      if (made) URL.revokeObjectURL(made)
    }
  }, [moment])

  return (
    <article className="space-y-1">
      <p className="text-xs text-slate-500">{SCENES[moment.scene].title}</p>
      {video ? (
        <video src={video.url} controls autoPlay muted loop playsInline className="w-full rounded-lg" />
      ) : (
        <p className="text-sm text-slate-400">{failed ?? 'Recording a clip…'}</p>
      )}
      <p className="text-sm">{moment.caption}</p>
      <div className="flex gap-3 text-xs">
        {video && (
          <a className="text-cyan-300 hover:underline" href={video.url} download={video.file}>
            Save
          </a>
        )}
        <button className="text-slate-400 hover:underline" onClick={() => onRemove(moment.id)}>
          Remove
        </button>
      </div>
    </article>
  )
}

export function Moments({ moments, ...rest }: Props) {
  if (moments.length === 0) return null
  return (
    <section className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <p className="text-xs text-slate-500">Moments</p>
      <div className="grid gap-4 sm:grid-cols-2">
        {moments.map((moment) => (
          <Card key={moment.id} moment={moment} {...rest} />
        ))}
      </div>
    </section>
  )
}
