// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))
vi.mock('../services/api', () => ({ API: '/api/v1', request }))
vi.mock('../pages-mode', () => ({ PAGES_DEMO: false, HOSTED_DEMO: false }))

import EquipmentEvidencePage from './EquipmentEvidencePage'

const file = (kind: string) => ({ id: kind, kind, name: `2. USAQUEN.${kind === 'sheet' ? 'xlsx' : kind === 'photo' ? 'jpg' : 'pdf'}`, bytes: 100, linked_item: null, issue: null, pages: 1, rotations: [0] })
const base = {
  id: 'a'.repeat(32),
  files: [file('sheet'), file('photo'), file('attendance')],
  rows: [{ item: '2', plate: '2250588', point: 'USAQUEN', issues: [], source_row: 2, status: 'completo', photos: [file('photo')], attendance: [file('attendance')] }],
  unlinked: [], sheet_mapping: null,
  job: { state: 'idle', progress: 0, message: '', items: [] },
}

let container: HTMLDivElement
let root: ReturnType<typeof createRoot>

beforeEach(async () => {
  ;(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  sessionStorage.setItem('siac_evidence_batch', base.id)
  sessionStorage.setItem('sigma_token', 'token-de-prueba')
  request.mockReset()
  request.mockResolvedValue(base)
  URL.createObjectURL = vi.fn(() => 'blob:resultado')
  URL.revokeObjectURL = vi.fn()
  HTMLAnchorElement.prototype.click = vi.fn()
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, blob: async () => new Blob(['resultado']) }))
  container = document.createElement('div')
  document.body.append(container)
  root = createRoot(container)
  await act(async () => { root.render(<EquipmentEvidencePage />) })
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  sessionStorage.clear()
  vi.unstubAllGlobals()
})

test('unifica los puntos completos antes de habilitar PDF y Word', async () => {
  const button = [...container.querySelectorAll('button')].find(item => item.textContent?.trim() === 'UNIFICAR ARCHIVOS')!
  const downloadPdf = [...container.querySelectorAll('button')].find(item => item.textContent?.includes('DESCARGAR PDF'))!
  const downloadWord = [...container.querySelectorAll('button')].find(item => item.textContent?.includes('DESCARGAR WORD'))!
  expect(button).not.toHaveProperty('disabled', true)
  expect(downloadPdf.hasAttribute('disabled')).toBe(true)
  expect(downloadWord.hasAttribute('disabled')).toBe(true)
  request.mockResolvedValueOnce({ ...base, job: { state: 'ready', progress: 100, message: 'Unificación terminada', items: ['2'] } })
  await act(async () => { button.click() })
  expect(request).toHaveBeenCalledWith(`/evidence/batches/${base.id}/unify`, 'POST', { items: ['2'] })
  expect(container.querySelector('[role="progressbar"]')?.getAttribute('aria-valuenow')).toBe('100')
  expect(downloadPdf.hasAttribute('disabled')).toBe(false)
  expect(downloadWord.hasAttribute('disabled')).toBe(false)
  await act(async () => { downloadPdf.click() })
  await act(async () => { downloadWord.click() })
  expect(fetch).toHaveBeenCalledWith(`/api/v1/evidence/batches/${base.id}/download/pdf`, expect.objectContaining({ method: 'GET' }))
  expect(fetch).toHaveBeenCalledWith(`/api/v1/evidence/batches/${base.id}/download/docx`, expect.objectContaining({ method: 'GET' }))
  const selected = container.querySelector<HTMLInputElement>('input[aria-label="Seleccionar ítem 2"]')!
  await act(async () => { selected.click(); selected.click() })
  expect(downloadPdf.hasAttribute('disabled')).toBe(true)
  expect(downloadWord.hasAttribute('disabled')).toBe(true)
})

test('muestra los botones deshabilitados desde el ingreso sin archivos', async () => {
  await act(async () => { root.unmount() })
  sessionStorage.removeItem('siac_evidence_batch')
  root = createRoot(container)
  await act(async () => { root.render(<EquipmentEvidencePage />) })
  const panel = [...container.querySelectorAll('section.evidence-panel')].find(item => item.textContent?.includes('Archivos del lote'))!
  const labels = ['UNIFICAR ARCHIVOS', 'DESCARGAR WORD DE EVIDENCIAS', 'DESCARGAR BORRADOR WORD (.docx)', 'DESCARGAR PDF DE EVIDENCIAS', 'DESCARGAR BORRADOR PDF', 'DESCARGAR BORRADORES POR PUNTO (.zip)']
  const buttons = [...panel.querySelectorAll('button')].filter(item => labels.some(label => item.textContent?.trim() === label))
  expect(buttons.map(item => item.textContent?.trim())).toEqual(labels)
  expect(buttons.every(item => item.disabled)).toBe(true)
  expect(panel.textContent).toContain('Esperando archivos')
})

test('confirma la carga y reemplaza una evidencia desde su propia zona', async () => {
  const photoZone = [...container.querySelectorAll('.evidence-zone')].find(zone => zone.textContent?.includes('Fotografías'))!
  expect(photoZone.textContent).toContain('Archivo subido correctamente')
  expect(photoZone.textContent).toContain('¿Deseas reemplazar alguno de estos archivos?')
  const calls: { method: string; url: string }[] = []
  vi.stubGlobal('XMLHttpRequest', class {
    status = 200
    responseText = JSON.stringify({ ...base, files: base.files.map(item => item.kind === 'photo' ? { ...item, id: 'new-photo', name: '2. USAQUEN nueva.jpg' } : item) })
    upload = { onprogress: null }
    onerror = null
    onload: (() => void) | null = null
    open(method: string, url: string) { calls.push({ method, url }) }
    setRequestHeader() { /* authorization is asserted by the API tests */ }
    send() { this.onload?.() }
  })
  const input = photoZone.querySelector<HTMLInputElement>('input[aria-label="Reemplazar 2. USAQUEN.jpg"]')!
  Object.defineProperty(input, 'files', { configurable: true, value: [new File(['nuevo'], '2. USAQUEN nueva.jpg', { type: 'image/jpeg' })] })
  await act(async () => { input.dispatchEvent(new Event('change', { bubbles: true })) })
  expect(calls).toEqual([{ method: 'PUT', url: `/api/v1/evidence/batches/${base.id}/files/photo` }])
  expect(photoZone.textContent).toContain('2. USAQUEN nueva.jpg')
  expect(photoZone.textContent).toContain('Archivo subido correctamente')
})

test('carga un archivo elegido aunque el selector se limpie antes de la respuesta', async () => {
  const photoZone = [...container.querySelectorAll('.evidence-zone')].find(zone => zone.textContent?.includes('Fotografías'))!
  const input = photoZone.querySelector<HTMLInputElement>('.evidence-upload input[type="file"]')!
  const name = '3. OTRO.jpg'
  let chosen = [new File(['foto'], name, { type: 'image/jpeg' })]
  let cleared = false
  Object.defineProperty(input, 'files', { configurable: true, get: () => chosen })
  Object.defineProperty(input, 'value', { configurable: true, get: () => '', set: () => { chosen = []; cleared = true } })
  let uploaded: File | null = null
  const secondRow = { ...base.rows[0], item: '3', plate: '123', point: 'OTRO', source_row: 3, photos: [{ ...file('photo'), id: 'extra-photo', name }], attendance: [{ ...file('attendance'), id: 'extra-attendance', name: '3. OTRO.pdf' }] }
  vi.stubGlobal('XMLHttpRequest', class {
    status = 200
    responseText = JSON.stringify({ ...base, files: [...base.files, { ...file('photo'), id: 'extra-photo', name }], rows: [...base.rows, secondRow] })
    upload = { onprogress: null }
    onerror = null
    onload: (() => void) | null = null
    open() { /* request target is checked by the replacement test */ }
    setRequestHeader() { /* authentication is handled by the upload helper */ }
    send(body: FormData) { uploaded = body.get('file') as File; this.onload?.() }
  })
  await act(async () => { input.dispatchEvent(new Event('change', { bubbles: true })) })
  expect(cleared).toBe(true)
  expect((uploaded as File | null)?.name).toBe(name)
  expect(photoZone.textContent).toContain('2 archivos subidos correctamente')
  expect(photoZone.textContent).toContain(name)
  expect(container.textContent).toContain('2 seleccionados')
  const unify = [...container.querySelectorAll('button')].find(item => item.textContent?.trim() === 'UNIFICAR ARCHIVOS')!
  await act(async () => { unify.click() })
  expect(request).toHaveBeenCalledWith(`/evidence/batches/${base.id}/unify`, 'POST', { items: ['2', '3'] })
})

test('al reabrir un lote anterior selecciona todos los puntos completos', async () => {
  await act(async () => { root.unmount() })
  const secondRow = { ...base.rows[0], item: '3', plate: '123', point: 'OTRO', source_row: 3 }
  request.mockResolvedValue({ ...base, rows: [...base.rows, secondRow], job: { state: 'ready', progress: 100, message: '', items: ['2'] } })
  root = createRoot(container)
  await act(async () => { root.render(<EquipmentEvidencePage />) })
  expect(container.textContent).toContain('2 seleccionados')
  expect(container.textContent).toContain('Se unirán 2 procesos completos')
  const downloadPdf = [...container.querySelectorAll('button')].find(item => item.textContent?.includes('DESCARGAR PDF'))!
  expect(downloadPdf.hasAttribute('disabled')).toBe(true)
  const unify = [...container.querySelectorAll('button')].find(item => item.textContent?.trim() === 'UNIFICAR ARCHIVOS')!
  await act(async () => { unify.click() })
  expect(request).toHaveBeenCalledWith(`/evidence/batches/${base.id}/unify`, 'POST', { items: ['2', '3'] })
})

test('restablece el lote completo solo después de confirmar', async () => {
  const confirm = vi.fn().mockReturnValueOnce(false).mockReturnValueOnce(true)
  vi.stubGlobal('confirm', confirm)
  const button = [...container.querySelectorAll('button')].find(item => item.textContent?.trim() === 'Restablecer proceso')!
  expect(button.hasAttribute('disabled')).toBe(false)
  await act(async () => { button.click() })
  expect(fetch).not.toHaveBeenCalled()
  expect(container.textContent).toContain('Archivo subido correctamente')
  await act(async () => { button.click() })
  expect(fetch).toHaveBeenCalledWith(`/api/v1/evidence/batches/${base.id}`, expect.objectContaining({ method: 'DELETE' }))
  expect(sessionStorage.getItem('siac_evidence_batch')).toBeNull()
  expect(container.textContent).toContain('Proceso restablecido')
  expect(container.textContent).not.toContain('Archivo subido correctamente')
  expect(button.hasAttribute('disabled')).toBe(true)
})

test('sugiere asistentes dudosos y exige revisión antes de generar el informe', async () => {
  vi.mocked(fetch).mockResolvedValue({ ok: true, json: async () => ({ place: 'Punto SIAC USAQUEN', date: '', attendees: [{ name: 'Persona de prueba', uncertain: true }], warnings: ['Verifica cada nombre'] }), blob: async () => new Blob(['docx']) } as Response)
  const point = container.querySelector<HTMLSelectElement>('.evidence-report-builder select')!
  await act(async () => { point.value = '2'; point.dispatchEvent(new Event('change', { bubbles: true })) })
  const read = [...container.querySelectorAll('button')].find(button => button.textContent?.includes('Intentar leer la planilla'))!
  await act(async () => { read.click() })
  expect(fetch).toHaveBeenCalledWith(`/api/v1/evidence/batches/${base.id}/reports/2/suggestions`, expect.objectContaining({ method: 'GET' }))
  expect(container.textContent).toContain('Persona de prueba')
  expect(container.textContent).toContain('Por confirmar')
  const copy = [...container.querySelectorAll('button')].find(button => button.textContent?.includes('Copiar sugerencias'))!
  await act(async () => { copy.click() })
  expect(container.querySelector<HTMLInputElement>('input[aria-label="Nombre del asistente 1"]')?.value).toBe('Persona de prueba')
  expect(container.querySelector<HTMLInputElement>('.evidence-confirm input')?.checked).toBe(false)
})

test('descarga el informe Word completo al terminar la unificación de cuatro evidencias', async () => {
  await act(async () => { root.unmount() })
  request.mockResolvedValue({ ...base, report_template: { name: 'formato.docx', bytes: 100 }, job: { state: 'ready', progress: 100, message: '', items: ['2'], report_ready: true } })
  root = createRoot(container)
  await act(async () => { root.render(<EquipmentEvidencePage />) })
  const report = [...container.querySelectorAll('button')].find(button => button.textContent?.trim() === 'DESCARGAR BORRADOR WORD (.docx)')!
  expect(report.hasAttribute('disabled')).toBe(false)
  await act(async () => { report.click() })
  expect(fetch).toHaveBeenCalledWith(`/api/v1/evidence/batches/${base.id}/download/report`, expect.objectContaining({ method: 'GET' }))
})

test('permite revisar la planilla institucional y guardar los datos antes de unificar', async () => {
  await act(async () => { root.unmount() })
  request.mockResolvedValue({ ...base, report_template: { name: 'formato.doc', bytes: 100, institutional: true } })
  root = createRoot(container)
  await act(async () => { root.render(<EquipmentEvidencePage />) })
  const point = container.querySelector<HTMLSelectElement>('select[aria-label="Punto para revisar"]')!
  await act(async () => { point.value = '2'; point.dispatchEvent(new Event('change', { bubbles: true })) })
  expect(container.textContent).toContain('Revisar datos del borrador institucional')
  const reviewed = container.querySelector<HTMLInputElement>('.evidence-confirm input')!
  await act(async () => { reviewed.click() })
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ ...base, report_template: { name: 'formato.doc', institutional: true }, report_reviews: { '2': { place: 'Punto SIAC USAQUEN', date: '', topic: '', responsible: '', attendees: [] } } }) }))
  const save = [...container.querySelectorAll('button')].find(button => button.textContent?.trim() === 'Guardar revisión del punto')!
  await act(async () => { save.click() })
  expect(fetch).toHaveBeenCalledWith(`/api/v1/evidence/batches/${base.id}/reports/2/review`, expect.objectContaining({ method: 'PUT' }))
  expect(container.textContent).toContain('Revisión guardada')
})

test('descarga los borradores institucionales separados cuando se eligen varios puntos', async () => {
  await act(async () => { root.unmount() })
  const second = { ...base.rows[0], item: '3', plate: '123', point: 'OTRO', source_row: 3 }
  request.mockResolvedValue({ ...base, rows: [...base.rows, second], report_template: { name: 'formato.doc', institutional: true }, job: { state: 'ready', progress: 100, message: '', items: ['2', '3'], report_ready: true, report_zip_ready: true, report_pdf_ready: true } })
  root = createRoot(container)
  await act(async () => { root.render(<EquipmentEvidencePage />) })
  const zip = [...container.querySelectorAll('button')].find(button => button.textContent?.trim() === 'DESCARGAR BORRADORES POR PUNTO (.zip)')!
  const single = [...container.querySelectorAll('button')].find(button => button.textContent?.trim() === 'DESCARGAR BORRADOR WORD (.docx)')!
  expect(zip.hasAttribute('disabled')).toBe(false)
  expect(single.hasAttribute('disabled')).toBe(true)
  await act(async () => { zip.click() })
  expect(fetch).toHaveBeenCalledWith(`/api/v1/evidence/batches/${base.id}/download/report-zip`, expect.objectContaining({ method: 'GET' }))
})
