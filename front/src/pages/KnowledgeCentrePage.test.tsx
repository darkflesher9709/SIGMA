// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))
vi.mock('../services/api', () => ({ API: '/api/v1', request }))
vi.mock('../pages-mode', () => ({ PAGES_DEMO: false }))

import KnowledgeCentrePage from './KnowledgeCentrePage'

const entity = { id: 4, kind: 'entity', page: 5, title: 'SECRETARÍA DE PLANEACIÓN', content: 'Sisbén y estratificación', confusion: '', exclusion: '', status: 'pendiente', document: 'entidad.pdf', version_id: 1, favorite: false }
request.mockImplementation((path: string) => {
  if (path === '/agent05/dashboard') return Promise.resolve({ counts: { dependencies: 0, entities: 1, rules: 0, pending: 1, no_vigente: 0, favorites: 0 }, admin: false })
  if (path === '/agent05/records' || path.startsWith('/agent05/search')) return Promise.resolve([entity])
  if (path === '/agent05/documents') return Promise.resolve([])
  if (path === '/agent05/academy') return Promise.resolve({ questions: [], attempts: [] })
  if (path === '/agent05/learning') return Promise.resolve([])
  return Promise.reject(new Error('Ruta inesperada'))
})

let container: HTMLDivElement
let root: ReturnType<typeof createRoot>

afterEach(() => { act(() => root.unmount()); container.remove(); request.mockClear() })

test('busca una entidad, abre su fuente y respeta el permiso de originales', async () => {
  ;(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  container = document.createElement('div'); document.body.append(container); root = createRoot(container)
  await act(async () => { root.render(<MemoryRouter initialEntries={['/knowledge?section=overview']}><KnowledgeCentrePage /></MemoryRouter>) })
  const search = container.querySelector<HTMLInputElement>('[aria-label="Buscar conocimiento"]')!
  await act(async () => { search.value = 'Sisbén'; search.dispatchEvent(new Event('input', { bubbles: true })); await new Promise(resolve => setTimeout(resolve, 300)) })
  const entitiesTab = [...container.querySelectorAll<HTMLButtonElement>('[role="tab"]')].find(button => button.textContent === 'Entidades')!
  act(() => entitiesTab.click())
  const row = container.querySelector<HTMLButtonElement>('.knowledge-row')!
  expect(row.textContent).toContain('PLANEACIÓN')
  act(() => row.click())
  expect(container.querySelector('[role="dialog"]')?.textContent).toContain('entidad.pdf · página 5')
  expect(container.querySelector('[role="dialog"]')?.textContent).not.toContain('Ver fuente original')
})
