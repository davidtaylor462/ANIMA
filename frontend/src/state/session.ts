import type { AgentState, Decision, MemoryItem, Role, ServerMessage, Stages } from '../transport/events'

export interface Line {
  role: Role
  turnId: number
  text: string
  final: boolean
  interrupted: boolean
}

export interface Turn {
  stages?: Stages
  responseMs?: number
  /** No response time to measure: a cut-in, what was said during one, or "stop". */
  unmeasured?: boolean
}

export interface TurnDecision {
  decision: Decision
  score: number | null
  silenceMs: number
}

export interface Mood {
  pleasure: number
  arousal: number
  dominance: number
  affinity: number
  movedBy: string
  note?: string
}

export interface Moment {
  id: number
  scene: Extract<ServerMessage, { type: 'moment' }>['scene']
  caption: string
}

export interface SessionState {
  /** Newest first. Kept across reconnects, until the page is reloaded. */
  moments: Moment[]
  momentCount: number
  status: AgentState
  lines: Line[]
  turns: Record<number, Turn>
  latestTurn: number | null
  /** The confirmed turn still waiting for the browser to hear its reply. */
  awaiting: number | null
  decision: TurnDecision | null
  mood: Mood | null
  /** Null until the server sends a list: it does so only when memory is on. */
  memories: MemoryItem[] | null
  memoryProblem: string | null
  /** Ids added or changed since the first list, and ids the latest reply used. */
  changed: number[]
  used: number[]
  memoryMs: number | null
  falseTurnEnds: number
  turnCount: number
  error: string | null
}

export type Action =
  | ServerMessage
  | { type: 'response_time'; turn_id: number; ms: number }
  | { type: 'reset' }
  | { type: 'remove_moment'; id: number }

export const initial: SessionState = {
  status: 'listening',
  moments: [],
  momentCount: 0,
  lines: [],
  turns: {},
  latestTurn: null,
  awaiting: null,
  decision: null,
  mood: null,
  memories: null,
  memoryProblem: null,
  changed: [],
  used: [],
  memoryMs: null,
  falseTurnEnds: 0,
  turnCount: 0,
  error: null,
}

const withTurn = (state: SessionState, id: number, patch: Turn) => ({
  ...state.turns,
  [id]: { ...state.turns[id], ...patch },
})

export function sessionReducer(state: SessionState, action: Action): SessionState {
  switch (action.type) {
    case 'reset':
      return { ...initial, moments: state.moments, momentCount: state.momentCount }
    case 'moment': {
      const id = state.momentCount + 1
      const moment = { id, scene: action.scene, caption: action.caption }
      return { ...state, momentCount: id, moments: [moment, ...state.moments].slice(0, 5) }
    }
    case 'remove_moment':
      return { ...state, moments: state.moments.filter((m) => m.id !== action.id) }
    case 'state':
      return { ...state, status: action.value }
    case 'error':
      return { ...state, awaiting: null, error: `${action.stage}: ${action.message}` }
    case 'response_time':
      return { ...state, awaiting: null, turns: withTurn(state, action.turn_id, { responseMs: action.ms }) }
    case 'turn_decision': {
      const { turn_id: id, decision, score, silence_ms: silenceMs } = action
      const unmeasured = ['cut_in', 'after_cut_in', 'stop'].includes(decision)
      return {
        ...state,
        decision: { decision, score, silenceMs },
        turns: unmeasured ? withTurn(state, id, { unmeasured }) : state.turns,
        awaiting: unmeasured && state.awaiting === id ? null : state.awaiting,
      }
    }
    case 'memories': {
      const before = state.memories && new Map(state.memories.map((m) => [m.id, m.updated]))
      const changed = action.items
        .filter((m) => state.changed.includes(m.id) || (before && before.get(m.id) !== m.updated))
        .map((m) => m.id)
      return { ...state, memories: action.items, memoryProblem: action.problem, changed }
    }
    case 'memory_used':
      return { ...state, used: action.ids, memoryMs: action.waited_ms }
    case 'mood': {
      const { pleasure, arousal, dominance, affinity, moved_by: movedBy, note } = action
      return { ...state, mood: { pleasure, arousal, dominance, affinity, movedBy, ...(note ? { note } : {}) } }
    }
    case 'timings':
      return {
        ...state,
        latestTurn: action.turn_id,
        falseTurnEnds: action.false_turn_ends,
        turnCount: action.turns,
        turns: withTurn(state, action.turn_id, { stages: action.stages }),
      }
    case 'transcript': {
      const { role, turn_id: turnId, text, final, interrupted } = action
      const index = state.lines.findIndex((l) => l.role === role && l.turnId === turnId)
      const lines = [...state.lines]
      const line = { role, turnId, text, final, interrupted }
      if (!text && !interrupted) {
        if (index >= 0) lines.splice(index, 1)
      } else if (index >= 0) lines[index] = line
      else lines.push(line)

      const confirmed = role === 'user' && final
      const awaiting = confirmed
        ? text ? (state.turns[turnId]?.unmeasured ? null : turnId) : state.awaiting === turnId ? null : state.awaiting
        : state.awaiting
      return { ...state, lines, awaiting, error: confirmed && text ? null : state.error }
    }
  }
}
