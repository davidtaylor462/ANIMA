import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import App from './App'

it('shows nothing about mood until the server sends one', () => {
  const html = renderToStaticMarkup(<App />)
  expect(html).not.toContain('mood')
  expect(html).not.toContain('Camera')
})
