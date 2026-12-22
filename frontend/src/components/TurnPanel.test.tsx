import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { TurnPanel } from './TurnPanel'

describe('TurnPanel', () => {
  it('shows the decision, the score and the silence waited', () => {
    const html = renderToStaticMarkup(<TurnPanel decision={{ decision: 'unfinished', score: 0.12, silenceMs: 224 }} />)
    expect(html).toContain('Sounds unfinished')
    expect(html).toContain('0.12')
    expect(html).toContain('224 ms')
  })

  it('has an empty state and copes with no score', () => {
    expect(renderToStaticMarkup(<TurnPanel decision={null} />)).toContain('No turn yet')
    const html = renderToStaticMarkup(<TurnPanel decision={{ decision: 'silence', score: null, silenceMs: 320 }} />)
    expect(html).toContain('—')
  })
})
