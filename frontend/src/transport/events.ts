export type Role = 'user' | 'assistant'
export type AgentState = 'listening' | 'thinking' | 'speaking'
export type Stages = Record<string, number>
export type Decision =
  | 'finished'
  | 'unfinished'
  | 'silence'
  | 'listening_sound'
  | 'cut_in'
  | 'after_cut_in'
  | 'stop'

export type ServerMessage =
  | { type: 'state'; value: AgentState }
  | { type: 'transcript'; role: Role; turn_id: number; text: string; final: boolean; interrupted: boolean }
  | { type: 'timings'; turn_id: number; stages: Stages; false_turn_ends: number; turns: number }
  | { type: 'turn_decision'; turn_id: number; decision: Decision; score: number | null; silence_ms: number }
  | {
      type: 'mood'
      pleasure: number
      arousal: number
      dominance: number
      affinity: number
      moved_by: string
      note?: string
    }
  | { type: 'error'; stage: 'stt' | 'llm' | 'tts'; message: string }

export type ClientMessage =
  | { type: 'client_timing'; turn_id: number; response_ms: number }
  | { type: 'face'; valence: number; arousal: number }
