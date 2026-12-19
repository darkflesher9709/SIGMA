// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, test, vi } from 'vitest'
import DependencyExplorer, { type Dependency } from './DependencyExplorer'

test('filtra, compara y abre dependencias desde el mapa', () => {
  ;(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  const items: Dependency[] = [
    { id: 1, kind: 'dependency', version_id: 2, page: 1, title: 'CONTROL INTERNO', content: 'Auditoría', confusion: 'Control Disciplinario', exclusion: 'Sanciones', status: 'pendiente', document: 'matrix.pdf', favorite: false },
    { id: 2, kind: 'dependency', version_id: 2, page: 2, title: 'SUBDIRECCIÓN DE JUVENTUD', content: 'Jóvenes con Oportunidades', confusion: '', exclusion: '', status: 'pendiente', document: 'matrix.pdf', favorite: false },
  ]
  const container = document.createElement('div'); document.body.append(container)
  const root = createRoot(container)
  const onOpen = vi.fn(); const onFavorite = vi.fn()
  act(() => root.render(<DependencyExplorer items={items} progress={[]} onOpen={onOpen} onFavorite={onFavorite} />))
  expect(container.querySelector('.dependency-inline-detail')?.textContent).toContain('Auditoría')
  const buttons = () => [...container.querySelectorAll<HTMLButtonElement>('button')]
  act(() => buttons().find(button => button.textContent === 'Subdirecciones')!.click())
  expect(container.querySelectorAll('.dependency-card')).toHaveLength(1)
  act(() => buttons().find(button => button.textContent === 'Comparar')!.click())
  const selects = container.querySelectorAll<HTMLSelectElement>('.dependency-compare-select select')
  act(() => { selects[0].value = '1'; selects[0].dispatchEvent(new Event('change', { bubbles: true })); selects[1].value = '2'; selects[1].dispatchEvent(new Event('change', { bubbles: true })) })
  expect(container.querySelectorAll('.dependency-compare-panel')).toHaveLength(2)
  expect(container.textContent).toContain('Sanciones')
  act(() => buttons().find(button => button.textContent === 'Mapa')!.click())
  act(() => buttons().find(button => button.getAttribute('aria-label')?.includes('Expandir servicios'))!.click())
  expect(container.querySelector('.dependency-map-node p')?.textContent).toContain('Jóvenes con Oportunidades')
  act(() => buttons().find(button => button.textContent?.includes('SUBDIRECCIÓN DE JUVENTUD'))!.click())
  expect(onOpen).toHaveBeenCalledWith(items[1])
  act(() => root.unmount()); container.remove()
})
