import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { MemoryItem } from '../transport/events'
import { confirmDeleteAll, MemoryInspector } from './MemoryInspector'

const items: MemoryItem[] = [
  { id: 1, kind: 'fact', text: 'Has a dog called Milo', feeling: null, follow_up: null, due: null, updated: '' },
  { id: 2, kind: 'event', text: 'Job interview', feeling: 'nervous', follow_up: 'How did it go?', due: '2026-12-22', updated: '' },
]
const render = (send?: () => void) =>
  renderToStaticMarkup(<MemoryInspector items={items} changed={[2]} used={[1]} problem={null} send={send} />)

describe('MemoryInspector', () => {
  it('lists facts and events and says which were used or are new', () => {
    const html = render(() => {})
    for (const text of ['Has a dog called Milo', 'Job interview', 'nervous', 'How did it go?', '2026-12-22', 'used in last reply', 'new']) {
      expect(html).toContain(text)
    }
    expect(html.match(/<button/g)).toHaveLength(3)
  })

  it('offers no delete while not connected', () => {
    expect(render()).not.toContain('<button')
  })

  it('asks before deleting everything', () => {
    const send = vi.fn()
    confirmDeleteAll(send, () => false)
    expect(send).not.toHaveBeenCalled()
    confirmDeleteAll(send, () => true)
    expect(send).toHaveBeenCalledWith({ type: 'memory_delete_all' })
  })
})
