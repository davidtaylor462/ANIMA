import type { TurnDecision } from '../state/session'
import type { Decision } from '../transport/events'

const LABELS: Record<Decision, string> = {
  finished: 'Sounds finished',
  unfinished: 'Sounds unfinished, waiting',
  silence: 'Silence only',
  listening_sound: 'Listening: “mm-hmm”',
  cut_in: 'Cutting in',
  after_cut_in: 'Answering what you said meanwhile',
  stop: 'Asked to stop',
}

export function TurnPanel({ decision }: { decision: TurnDecision | null }) {
  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <p className="text-xs text-slate-500">Turn decision</p>
      {decision ? (
        <>
          <p className="text-lg text-cyan-300">{LABELS[decision.decision]}</p>
          <dl className="mt-2 flex justify-between text-xs">
            <div>
              <dt className="text-slate-500">Smart Turn score</dt>
              <dd className="font-mono">{decision.score == null ? '—' : decision.score.toFixed(2)}</dd>
            </div>
            <div className="text-right">
              <dt className="text-slate-500">Silence waited</dt>
              <dd className="font-mono">{decision.silenceMs} ms</dd>
            </div>
          </dl>
        </>
      ) : (
        <p className="text-sm text-slate-500">No turn yet.</p>
      )}
    </section>
  )
}
