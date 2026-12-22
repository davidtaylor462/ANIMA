import { describe, expect, it } from 'vitest'
import { ResponseTimer } from './responseTimer'

const speech = (t: ResponseTimer) => {
  t.push(0, 0.2, 0)
  t.push(100, 0.2, 0)
  t.push(400, 0, 0)
}

describe('ResponseTimer', () => {
  it('measures quiet mic to reply onset, once', () => {
    const t = new ResponseTimer()
    speech(t)
    t.arm()
    expect(t.push(850, 0, 0.1)).toBe(750)
    t.push(860, 0, 0)
    expect(t.push(870, 0, 0.1)).toBeNull()
  })

  it('is not shortened by a key click while the reply is awaited', () => {
    const t = new ResponseTimer()
    speech(t)
    t.arm()
    t.push(600, 0.2, 0)
    t.push(610, 0, 0)
    expect(t.push(850, 0, 0.1)).toBe(750)
  })

  it('ignores a sound that plays while no reply is awaited', () => {
    const t = new ResponseTimer()
    speech(t)
    expect(t.push(500, 0, 0.1)).toBeNull()
    t.push(510, 0, 0)
    t.arm()
    expect(t.push(850, 0, 0.1)).toBe(750)
  })

  it('records nothing if the mic is loud when the reply starts', () => {
    const t = new ResponseTimer()
    speech(t)
    t.arm()
    expect(t.push(850, 0.2, 0.1)).toBeNull()
    t.push(900, 0, 0)
    expect(t.push(950, 0, 0.1)).toBeNull()
  })

  it('stops waiting when disarmed', () => {
    const t = new ResponseTimer()
    speech(t)
    t.arm()
    t.disarm()
    expect(t.push(850, 0, 0.1)).toBeNull()
  })

  it('ignores a reply with no speech before it', () => {
    const t = new ResponseTimer()
    t.arm()
    expect(t.push(5, 0, 0.1)).toBeNull()
  })
})

describe('after a turn that never got a reply', () => {
  it('measures the next turn from its own speech', () => {
    for (const release of [true, false]) {
      const t = new ResponseTimer()
      speech(t)
      t.arm()
      t.push(20000, 0.2, 0) // the next turn's speech, while still waiting
      t.push(21000, 0, 0)
      if (release) t.disarm()
      t.arm()
      expect(t.push(21500, 0, 0.1)).toBe(1500)
    }
  })
})
