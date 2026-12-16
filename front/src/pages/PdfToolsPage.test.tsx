// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

const { uploadPdf } = vi.hoisted(() => ({ uploadPdf: vi.fn() }))
vi.mock('../services/api', () => ({
  request: vi.fn().mockResolvedValue({ libreoffice: false }),
  uploadPdf,
}))

import PdfToolsPage from './PdfToolsPage'

let container: HTMLDivElement
let root: ReturnType<typeof createRoot>

beforeEach(async () => {
  ;(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  Element.prototype.scrollIntoView = vi.fn()
  window.requestAnimationFrame = callback => { callback(0); return 1 }
  vi.stubGlobal('crypto', { randomUUID: vi.fn().mockReturnValueOnce('uno').mockReturnValueOnce('dos') })
  URL.createObjectURL = vi.fn(() => 'blob:prueba')
  URL.revokeObjectURL = vi.fn()
  HTMLAnchorElement.prototype.click = vi.fn()
  uploadPdf.mockReset()
  container = document.createElement('div')
  document.body.append(container)
  root = createRoot(container)
  await act(async () => { root.render(<PdfToolsPage />) })
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  vi.unstubAllGlobals()
})

test('elegir cualquier herramienta abre su espacio de trabajo', () => {
  const cards = [...container.querySelectorAll<HTMLButtonElement>('.pdf-tool-card')]
  expect(cards.length).toBe(21)
  for (const card of cards) {
    act(() => card.click())
    expect(card.getAttribute('aria-pressed')).toBe('true')
    expect(container.querySelector('.pdf-work-panel h3')?.textContent).toBe(card.querySelector('strong')?.textContent)
  }
  expect(Element.prototype.scrollIntoView).toHaveBeenCalledTimes(cards.length)
})

test('unir PDF envía dos archivos y ofrece el resultado', async () => {
  const merge = [...container.querySelectorAll<HTMLButtonElement>('.pdf-tool-card')].find(card => card.querySelector('strong')?.textContent === 'Unir PDF')!
  act(() => merge.click())
  const input = container.querySelector<HTMLInputElement>('.pdf-hidden-input')!
  const files = [new File(['%PDF-1.4'], 'uno.pdf', { type: 'application/pdf' }), new File(['%PDF-1.4'], 'dos.pdf', { type: 'application/pdf' })]
  Object.defineProperty(input, 'files', { configurable: true, value: files })
  act(() => input.dispatchEvent(new Event('change', { bubbles: true })))
  uploadPdf.mockResolvedValue({ blob: new Blob(['resultado']), filename: 'pdf-unido.pdf' })
  await act(async () => { container.querySelector<HTMLButtonElement>('.pdf-process')!.click() })
  expect(uploadPdf).toHaveBeenCalledWith('unir', files, expect.any(Object), null)
  expect(container.querySelector('.pdf-success')?.textContent).toContain('pdf-unido.pdf')
})
