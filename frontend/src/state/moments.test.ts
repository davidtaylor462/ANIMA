import { expect, it } from 'vitest'
import type { ServerMessage } from '../transport/events'
import { initial, sessionReducer } from './session'

const moment = (turn_id: number): ServerMessage => ({ type: 'moment', turn_id, scene: 'rain', caption: `c${turn_id}` })

it('keeps the newest five clips, newest first, across a reconnect', () => {
  let s = [1, 2, 3, 4, 5, 6].map(moment).reduce(sessionReducer, initial)
  expect(s.moments.map((m) => m.caption)).toEqual(['c6', 'c5', 'c4', 'c3', 'c2'])
  s = sessionReducer(sessionReducer(s, { type: 'reset' }), moment(1))
  expect(s.moments).toHaveLength(5)
  expect(new Set(s.moments.map((m) => m.id)).size).toBe(5)
  s = sessionReducer(s, { type: 'remove_moment', id: s.moments[0].id })
  expect(s.moments).toHaveLength(4)
})
