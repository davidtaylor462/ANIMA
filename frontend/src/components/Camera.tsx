import { useRef, useState } from 'react'
import type { ClientMessage } from '../transport/events'
import { useFaceSignals } from '../vision/useFaceSignals'

/** Off until asked. Unmounting (stop or a dropped call) releases the camera. */
export function Camera({ send }: { send: (message: ClientMessage) => void }) {
  const [on, setOn] = useState(false)
  const video = useRef<HTMLVideoElement>(null)
  const note = useFaceSignals(on, video, send)

  return (
    <section className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={on} onChange={(event) => setOn(event.target.checked)} />
        Camera (facial expression only; video stays in this browser)
      </label>
      <video ref={video} muted playsInline className={on ? 'w-40 -scale-x-100 rounded-md' : 'hidden'} />
      {note && <p className="text-xs text-amber-300">{note}</p>}
    </section>
  )
}
