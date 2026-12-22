export type Role = 'user' | 'assistant'
export type AgentState = 'listening' | 'thinking' | 'speaking'
export type Stages = Record<string, number>

export type ServerMessage =
  | { type: 'state'; value: AgentState }
  | { type: 'transcript'; role: Role; turn_id: number; text: string; final: boolean; interrupted: boolean }
  | { type: 'timings'; turn_id: number; stages: Stages; false_turn_ends: number; turns: number }
  | { type: 'error'; stage: 'stt' | 'llm' | 'tts'; message: string }

export type ClientMessage = { type: 'client_timing'; turn_id: number; response_ms: number }
