import { describe, expect, it } from 'vitest'
import type { ServerMessage } from '../transport/events'
import { initial, sessionReducer } from './session'

const say = (text: string, final: boolean, extra: Partial<Extract<ServerMessage, { type: 'transcript' }>> = {}) =>
  ({ type: 'transcript', role: 'user', turn_id: 1, text, final, interrupted: false, ...extra }) as const

describe('sessionReducer', () => {
  it('updates a transcript line in place', () => {
    const s = [say('hel', false), say('hello', true)].reduce(sessionReducer, initial)
    expect(s.lines.map((l) => l.text)).toEqual(['hello'])
  })

  it('removes a line that was taken back, but keeps an interrupted one', () => {
    let s = [say('I want', true), say('', true)].reduce(sessionReducer, initial)
    expect(s.lines).toEqual([])
    s = sessionReducer(s, say('', true, { role: 'assistant', interrupted: true }))
    expect(s.lines).toHaveLength(1)
  })

  it('gives a response time to the turn awaiting one, once', () => {
    let s = sessionReducer(initial, say('hi', true))
    expect(s.awaiting).toBe(1)
    s = sessionReducer(s, { type: 'response_time', turn_id: 1, ms: 700 })
    expect(s.turns[1].responseMs).toBe(700)
    expect(s.awaiting).toBeNull()
  })

  it('keeps stage timings and counts, and clears an error on the next turn', () => {
    let s = sessionReducer(initial, { type: 'error', stage: 'llm', message: 'rate limited' })
    expect(s.error).toBe('llm: rate limited')
    s = sessionReducer(s, say('again', true, { turn_id: 2 }))
    expect(s.error).toBeNull()
    s = sessionReducer(s, { type: 'timings', turn_id: 2, stages: { turn_confirmed: 320 }, false_turn_ends: 1, turns: 3 })
    expect([s.turns[2].stages?.turn_confirmed, s.falseTurnEnds, s.turnCount]).toEqual([320, 1, 3])
  })
})
