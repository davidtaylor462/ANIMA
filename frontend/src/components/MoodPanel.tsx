import type { Mood } from '../state/session'

const AXES = [
  ['pleasure', 'Pleasure'],
  ['arousal', 'Arousal'],
  ['dominance', 'Dominance'],
] as const

const signed = (v: number) => `${v > 0 ? '+' : ''}${v.toFixed(2)}`

export function MoodPanel({ mood }: { mood: Mood | null }) {
  return (
    <section className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <p className="text-xs text-slate-500">Anima's mood</p>
      {mood ? (
        <>
          {AXES.map(([key, label]) => (
            <div key={key} className="text-xs">
              <div className="flex justify-between">
                <span>{label}</span>
                <span className="font-mono">{signed(mood[key])}</span>
              </div>
              {/* -1 to 1, growing from the middle */}
              <div className="relative h-1.5 rounded bg-slate-800">
                <div
                  className={`absolute h-full rounded ${mood[key] < 0 ? 'bg-amber-500' : 'bg-cyan-500'}`}
                  style={{ left: `${50 + Math.min(0, mood[key]) * 50}%`, width: `${Math.abs(mood[key]) * 50}%` }}
                />
              </div>
            </div>
          ))}
          <p className="flex justify-between text-xs">
            <span>Affinity</span>
            <span className="font-mono">{Math.round(mood.affinity * 100)}%</span>
          </p>
          {mood.note && <p className="text-xs text-amber-300">{mood.note}</p>}
          {mood.movedBy && <p className="text-xs text-slate-500">Last moved by {mood.movedBy}</p>}
        </>
      ) : (
        <p className="text-sm text-slate-500">No mood yet.</p>
      )}
    </section>
  )
}
