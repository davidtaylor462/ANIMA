import { describe, expect, it } from 'vitest'
import type { MemoryItem, ServerMessage } from '../transport/events'
import { initial, sessionReducer } from './session'

const item = (id: number, text: string): MemoryItem =>
  ({ id, kind: 'fact', text, feeling: null, follow_up: null, due: null, updated: text })
const list = (...items: MemoryItem[]): ServerMessage => ({ type: 'memories', items, problem: null })

describe('memory', () => {
  it('marks what is new or changed, but not the first list', () => {
    let s = sessionReducer(initial, list(item(1, 'a')))
    expect(s.changed).toEqual([])
    s = sessionReducer(s, list(item(1, 'b'), item(2, 'c')))
    expect(s.changed).toEqual([1, 2])
    s = sessionReducer(s, list(item(2, 'c')))
    expect(s.changed).toEqual([2])
  })

  it('keeps what the latest reply used and what it cost', () => {
    const s = sessionReducer(initial, { type: 'memory_used', turn_id: 3, ids: [2], waited_ms: 4 })
    expect([s.used, s.memoryMs]).toEqual([[2], 4])
  })
})
