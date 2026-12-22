import type { ClientMessage, MemoryItem } from '../transport/events'

type Send = (message: ClientMessage) => void

const KINDS = [
  ['fact', 'Facts'],
  ['event', 'Events'],
] as const

export function confirmDeleteAll(send: Send, ask: (question: string) => boolean = (q) => window.confirm(q)) {
  if (ask('Delete everything Anima remembers about you? This cannot be undone.')) send({ type: 'memory_delete_all' })
}

interface Props {
  items: MemoryItem[]
  changed: number[]
  used: number[]
  problem: string | null
  /** Absent while not connected: the list can be read but not edited. */
  send?: Send
}

export function MemoryInspector({ items, changed, used, problem, send }: Props) {
  return (
    <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <div className="flex items-center justify-between">
        <p className="text-xs text-slate-500">What Anima remembers</p>
        {send && items.length > 0 && (
          <button className="text-xs text-red-300 hover:underline" onClick={() => confirmDeleteAll(send)}>
            Delete all
          </button>
        )}
      </div>
      {problem && <p className="text-xs text-amber-300">{problem}</p>}
      {items.length === 0 && <p className="text-sm text-slate-500">Nothing yet.</p>}
      <div className="max-h-80 space-y-3 overflow-y-auto">
        {KINDS.map(([kind, title]) => {
          const list = items.filter((m) => m.kind === kind)
          if (list.length === 0) return null
          return (
            <div key={kind} className="space-y-1">
              <p className="text-xs uppercase tracking-wide text-slate-500">{title}</p>
              {list.map((m) => (
                <div
                  key={m.id}
                  className={`flex items-start justify-between gap-2 rounded px-2 py-1 text-sm ${
                    changed.includes(m.id) ? 'bg-cyan-950/60' : ''
                  }`}
                >
                  <div>
                    <p>{m.text}</p>
                    <p className="text-xs text-slate-500">
                      {[m.feeling, m.follow_up && `to ask: ${m.follow_up}`, m.due].filter(Boolean).join(' · ')}
                    </p>
                    {changed.includes(m.id) && <span className="mr-2 text-xs text-cyan-300">new</span>}
                    {used.includes(m.id) && <span className="text-xs text-emerald-300">used in last reply</span>}
                  </div>
                  {send && (
                    <button
                      aria-label={`Delete: ${m.text}`}
                      className="text-xs text-slate-500 hover:text-red-300"
                      onClick={() => send({ type: 'memory_delete', id: m.id })}
                    >
                      Delete
                    </button>
                  )}
                </div>
              ))}
            </div>
          )
        })}
      </div>
    </section>
  )
}
