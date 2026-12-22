import type { AgentState } from '../transport/events'

export type Phase = 'idle' | 'connecting' | 'live' | 'dropped'

const BADGE: Record<AgentState, string> = {
  listening: 'border-cyan-500/40 text-cyan-300',
  thinking: 'border-amber-500/40 text-amber-300',
  speaking: 'border-fuchsia-500/40 text-fuchsia-300',
}

const LABEL: Record<Phase, string> = { idle: 'Start', connecting: 'Connecting…', live: 'Stop', dropped: 'Reconnect' }

export function Controls(props: { phase: Phase; status: AgentState; onStart(): void; onStop(): void }) {
  const { phase, status, onStart, onStop } = props
  return (
    <div className="flex items-center gap-3">
      {phase === 'live' && (
        <span className={`rounded-full border px-3 py-1 text-sm capitalize ${BADGE[status]}`}>{status}</span>
      )}
      {phase === 'dropped' && <span className="text-sm text-amber-300">Connection lost.</span>}
      <button
        type="button"
        disabled={phase === 'connecting'}
        onClick={phase === 'live' ? onStop : onStart}
        className="rounded-md bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
      >
        {LABEL[phase]}
      </button>
    </div>
  )
}
