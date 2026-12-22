import { useEffect, useRef } from 'react'
import type { Line } from '../state/session'

export function Transcript({ lines }: { lines: Line[] }) {
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => {
    end.current?.scrollIntoView({ block: 'nearest' }) // may return a promise: keep it out of the cleanup slot
  }, [lines])

  return (
    <section className="flex h-[60vh] flex-col gap-3 overflow-y-auto rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      {lines.length === 0 && <p className="text-sm text-slate-500">Press Start and say hello.</p>}
      {lines.map((line) => (
        <div key={`${line.role}-${line.turnId}`} className={line.role === 'user' ? 'self-end text-right' : 'self-start'}>
          <p className="text-xs text-slate-500">{line.role === 'user' ? 'You' : 'Anima'}</p>
          <p className={`max-w-md ${line.final ? '' : 'text-slate-400'}`}>
            {line.text || <span className="text-slate-500">Nothing was heard.</span>}
          </p>
          {line.interrupted && <p className="text-xs text-amber-300">interrupted</p>}
        </div>
      ))}
      <div ref={end} />
    </section>
  )
}
