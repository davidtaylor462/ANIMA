import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { MoodPanel } from './MoodPanel'

describe('MoodPanel', () => {
  it('shows each value, affinity and what moved it', () => {
    const html = renderToStaticMarkup(
      <MoodPanel mood={{ pleasure: -0.5, arousal: 0.25, dominance: 0, affinity: 0.3, movedBy: 'words' }} />,
    )
    for (const text of ['Pleasure', '-0.50', 'Arousal', '+0.25', 'Dominance', 'Affinity', '30%', 'words']) {
      expect(html).toContain(text)
    }
  })
  it('has an empty state', () => {
    expect(renderToStaticMarkup(<MoodPanel mood={null} />)).toContain('No mood yet')
  })
})

it('says when word ratings have stopped', () => {
  const html = renderToStaticMarkup(
    <MoodPanel mood={{ pleasure: 0, arousal: 0, dominance: 0, affinity: 0.3, movedBy: '', note: 'word ratings unavailable' }} />,
  )
  expect(html).toContain('word ratings unavailable')
})
