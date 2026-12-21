import { PAGES_DEMO } from '../pages-mode'

// In production, serve the frontend and API behind the same origin when possible.
export const API = (import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000/api/v1' : '/api/v1')).replace(/\/$/, '')

export async function request<T>(path: string, method: 'GET' | 'POST' | 'PATCH' | 'DELETE' = 'GET', body?: unknown): Promise<T> {
  if (PAGES_DEMO) throw new Error('Esta función requiere el servidor de SIAC IA. GitHub Pages muestra solo la interfaz de demostración.')
  const token = sessionStorage.getItem('sigma_token')
  const response = await fetch(`${API}${path}`, {
    method,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({})) as { detail?: string }
    if (response.status === 401 && path !== '/auth/login') {
      sessionStorage.removeItem('sigma_token')
      location.reload()
    }
    throw new Error(error.detail || `Error del servidor (${response.status})`)
  }
  return response.json() as Promise<T>
}

export async function uploadPdf(operation: string, files: File[], options: Record<string, string>, signature?: File | null): Promise<{ blob: Blob; filename: string }> {
  if (PAGES_DEMO) throw new Error('Las herramientas PDF requieren el servidor de SIAC IA y no están disponibles en GitHub Pages.')
  const form = new FormData()
  files.forEach(file => form.append('files', file))
  Object.entries(options).forEach(([key, value]) => form.append(key, value))
  if (signature) form.append('signature', signature)
  const token = sessionStorage.getItem('sigma_token')
  const response = await fetch(`${API}/pdf/${operation}`, {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: form,
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({})) as { detail?: string }
    if (response.status === 401) {
      sessionStorage.removeItem('sigma_token')
      location.reload()
    }
    if (response.status === 404) throw new Error('El backend abierto aún no tiene las herramientas PDF. Reinícialo con el comando del README y vuelve a intentarlo.')
    throw new Error(error.detail || `No se pudo procesar el archivo (${response.status}).`)
  }
  const disposition = response.headers.get('Content-Disposition') || ''
  const filename = disposition.match(/filename="?([^";]+)"?/)?.[1] || 'resultado.pdf'
  return { blob: await response.blob(), filename }
}
