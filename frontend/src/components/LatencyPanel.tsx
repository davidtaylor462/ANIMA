import type { SessionState } from '../state/session'
import { percentile } from '../state/stats'

const STAGES: [string, string][] = [
  ['turn_confirmed', 'End-of-turn wait'],
  ['transcript_final', 'Transcript final'],
  ['llm_first_token', 'Model first token'],
  ['first_clause', 'First clause'],
  ['tts_first_audio', 'Voice first audio'],
  ['audio_first_sent', 'First audio sent'],
]

const ms = (value: number | null | undefined) => (value == null ? '—' : `${value} ms`)

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-xs text-slate-500">{label}</p>
      <p className="font-mono text-lg">{value}</p>
    </div>
  )
}

export function LatencyPanel({ state }: { state: SessionState }) {
  const measured = Object.values(state.turns).flatMap((t) => (t.responseMs == null ? [] : [t.responseMs]))
  const latest = state.latestTurn == null ? undefined : state.turns[state.latestTurn]
  const stages = latest?.stages ?? {}
  const scale = Math.max(1, latest?.responseMs ?? 0, ...Object.values(stages))

  return (
    <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <div>
        <p className="text-xs text-slate-500">Response time, last turn</p>
        <p className="font-mono text-4xl text-cyan-300">{ms(latest?.responseMs)}</p>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Stat label="Median" value={ms(percentile(measured, 50))} />
        <Stat label="95th percentile" value={ms(percentile(measured, 95))} />
        <Stat label="Replies" value={String(state.turnCount)} />
        <Stat label="False turn ends" value={String(state.falseTurnEnds)} />
      </div>
      <div className="space-y-2">
        <p className="text-xs text-slate-500">Time after you stopped speaking (stages overlap)</p>
        {STAGES.map(([key, label]) => (
          <div key={key} className="text-xs">
            <div className="flex justify-between">
              <span>{label}</span>
              <span className="font-mono">{ms(stages[key])}</span>
            </div>
            <div className="h-1.5 rounded bg-slate-800">
              <div className="h-full rounded bg-cyan-500" style={{ width: `${((stages[key] ?? 0) / scale) * 100}%` }} />
            </div>
          </div>
        ))}
      </div>
      {state.memoryMs != null && <p className="text-xs">Memory added {ms(state.memoryMs)} to the last reply.</p>}
      <p className="text-xs text-slate-500">Measured in the browser. Excludes microphone and speaker hardware delay.</p>
    </section>
  )
}
