import { describe, expect, it } from 'vitest'
import { ResponseTimer } from './responseTimer'

describe('ResponseTimer', () => {
  it('measures quiet mic to reply onset', () => {
    const t = new ResponseTimer()
    t.push(0, 0.2, 0)
    t.push(100, 0.2, 0)
    t.push(400, 0, 0)
    expect(t.push(850, 0, 0.1)).toBe(750)
    expect(t.push(860, 0, 0.1)).toBeNull()
  })

  it('ignores a reply with no speech before it', () => {
    expect(new ResponseTimer().push(5, 0, 0.1)).toBeNull()
  })

  it('does not count a sound made while the reply is already playing', () => {
    const t = new ResponseTimer()
    t.push(0, 0, 0.1)
    t.push(10, 0.2, 0.1)
    expect(t.push(20, 0, 0.1)).toBeNull()
  })
})
