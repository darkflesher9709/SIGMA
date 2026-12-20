// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

vi.mock('./pages/KnowledgeCentrePage', () => ({ default: () => { const location = useLocation(); return <div data-testid="knowledge-location">{location.search}</div> } }))
vi.mock('./pages/PdfToolsPage', () => ({ default: () => <div>PDF</div> }))
vi.mock('./pages-mode', () => ({ PAGES_DEMO: false, HOSTED_DEMO: false }))

import App from './App'

let root: ReturnType<typeof createRoot>
let container: HTMLDivElement
afterEach(() => { act(() => root.unmount()); container.remove(); sessionStorage.clear() })

test('el menú de Conocimiento despliega secciones y conserva la opción activa', () => {
  ;(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  sessionStorage.setItem('sigma_token', 'test-token')
  sessionStorage.setItem('sigma_name', 'Alexander Sabogal')
  container = document.createElement('div'); document.body.append(container); root = createRoot(container)
  act(() => root.render(<MemoryRouter initialEntries={['/knowledge?section=overview']}><App /></MemoryRouter>))
  expect(container.querySelectorAll('.knowledge-subnav-link')).toHaveLength(7)
  const link = [...container.querySelectorAll<HTMLAnchorElement>('.knowledge-subnav-link')].find(item => item.textContent === 'Entidades')!
  act(() => link.click())
  expect(container.querySelector('[data-testid="knowledge-location"]')?.textContent).toBe('?section=entity')
  expect(link.getAttribute('aria-current')).toBe('page')
  const toggle = container.querySelector<HTMLButtonElement>('.knowledge-toggle')!
  act(() => toggle.click())
  expect(toggle.getAttribute('aria-expanded')).toBe('false')
  expect(container.querySelector('.knowledge-subnav')).toBeNull()
  act(() => toggle.click())
  expect(container.querySelectorAll('.knowledge-subnav-link')).toHaveLength(7)
})
