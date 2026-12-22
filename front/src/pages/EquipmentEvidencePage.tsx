import { useEffect, useMemo, useState } from 'react'
import { CheckCircle2, Download, FileImage, FileSpreadsheet, FileText, RotateCw, Trash2, UploadCloud, X } from 'lucide-react'
import { API, request } from '../services/api'
import { HOSTED_DEMO, PAGES_DEMO } from '../pages-mode'
import './equipment-evidence.css'

type EvidenceFile = { id: string; kind: 'sheet' | 'photo' | 'attendance'; name: string; bytes: number; pages?: number; rotations?: number[]; rotation?: number; linked_item: string | null; issue: string | null; order?: number; sheets?: string[] }
type EvidenceRow = { item: string; plate: string; point: string; issues: string[]; source_row: number; status: string; photos: EvidenceFile[]; attendance: EvidenceFile[] }
type Unification = { state: 'idle' | 'processing' | 'ready' | 'partial' | 'error'; progress: number; message: string; items: string[]; report_ready?: boolean; report_pdf_ready?: boolean; report_zip_ready?: boolean; report_error?: string }
type ReportReview = { place: string; date: string; topic: string; responsible: string; attendees: { name: string; role: string; department: string }[] }
type Batch = { id: string; files: EvidenceFile[]; rows: EvidenceRow[]; unlinked: EvidenceFile[]; sheet_mapping: { sheet: string; header_row: number; item_col: number; combined_col: number; plate_col: number; point_col: number } | null; report_template?: { name: string; bytes: number; institutional?: boolean } | null; report_reviews?: Record<string, ReportReview>; job: Unification }
type ReportSuggestions = { place: string; date: string; topic: string; responsible: string; attendees: { name: string; uncertain: boolean }[]; warnings: string[] }

const zones = [
  { kind: 'sheet', title: '1 · Entrega de equipos SIAC', desc: 'Archivo XLSX con localidad y placa; el ítem es opcional', accept: '.xlsx', icon: FileSpreadsheet },
  { kind: 'photo', title: '2 · Fotografías', desc: 'JPG, JPEG, PNG o WEBP · varias por punto', accept: '.jpg,.jpeg,.png,.webp', icon: FileImage },
  { kind: 'attendance', title: '3 · Planillas de asistencia', desc: 'PDF · una o varias planillas por punto', accept: '.pdf', icon: FileText },
] as const

function tokenHeader(): HeadersInit { const token = sessionStorage.getItem('sigma_token'); return token ? { Authorization: `Bearer ${token}` } : {} }

async function apiResponse(path: string, method: string, body?: BodyInit, json = false): Promise<Response> {
  const response = await fetch(`${API}${path}`, { method, headers: { ...tokenHeader(), ...(json ? { 'Content-Type': 'application/json' } : {}) }, body })
  if (!response.ok) {
    const error = await response.json().catch(() => ({})) as { detail?: string }
    throw new Error(error.detail || `Error del servidor (${response.status})`)
  }
  return response
}

function uploadFile(batchId: string, kind: string, file: File, onProgress: (value: number) => void, replaceId?: string): Promise<Batch> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open(replaceId ? 'PUT' : 'POST', `${API}/evidence/batches/${batchId}/files${replaceId ? `/${replaceId}` : ''}`)
    const token = sessionStorage.getItem('sigma_token')
    if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`)
    xhr.upload.onprogress = event => { if (event.lengthComputable) onProgress(Math.round(event.loaded / event.total * 100)) }
    xhr.onerror = () => reject(new Error('No se pudo conectar con el servidor. Comprueba que el backend esté encendido.'))
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) resolve(JSON.parse(xhr.responseText) as Batch)
      else { let detail = xhr.status === 404 ? 'El servidor no reconoce esta carga. Reinicia el backend con la versión actual del proyecto.' : `Error del servidor (${xhr.status})`; try { detail = JSON.parse(xhr.responseText).detail || detail } catch { /* response not JSON */ } reject(new Error(detail)) }
    }
    const form = new FormData()
    form.append('kind', kind)
    form.append('file', file)
    xhr.send(form)
  })
}

function missingEvidence(row: EvidenceRow): string {
  const record = `Ítem ${row.item} · ${row.point || 'Punto sin nombre'}`
  if (row.status === 'faltan fotos') return `${record}: faltan fotografías`
  if (row.status === 'falta planilla') return `${record}: falta planilla PDF de asistencia`
  if (row.status === 'faltan ambos') return `${record}: faltan fotografías y planilla PDF de asistencia`
  return `${record}: ${row.issues.join(', ') || 'revisa los archivos asociados'}`
}

export default function EquipmentEvidencePage() {
  const [batch, setBatch] = useState<Batch | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [progress, setProgress] = useState<Record<string, number>>({})
  const [fileErrors, setFileErrors] = useState<Record<string, string>>({})
  const [filter, setFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('todos')
  const [selected, setSelected] = useState<string[]>([])
  const [selectionDirty, setSelectionDirty] = useState(false)
  const [autoSelect, setAutoSelect] = useState(true)
  const [activity, setActivity] = useState('')
  const [preview, setPreview] = useState<{ file: EvidenceFile; page: number; url: string } | null>(null)
  const [mappingOpen, setMappingOpen] = useState(false)
  const [mapping, setMapping] = useState({ sheet: '', header_row: 1, item_col: 1, combined_col: 2, plate_col: 0, point_col: 0 })
  const [reportItem, setReportItem] = useState('')
  const [reportPlace, setReportPlace] = useState('')
  const [reportDate, setReportDate] = useState('')
  const [reportTopic, setReportTopic] = useState('')
  const [reportResponsible, setReportResponsible] = useState('')
  const [attendees, setAttendees] = useState([{ name: '', role: '', department: '' }])
  const [reportError, setReportError] = useState('')
  const [reportBusy, setReportBusy] = useState(false)
  const [reportSuggestions, setReportSuggestions] = useState<ReportSuggestions | null>(null)
  const [reportReviewed, setReportReviewed] = useState(false)

  useEffect(() => {
    if (PAGES_DEMO) return
    const id = sessionStorage.getItem('siac_evidence_batch')
    if (id) request<Batch>(`/evidence/batches/${id}`).then(setBatch).catch(() => sessionStorage.removeItem('siac_evidence_batch'))
  }, [])
  useEffect(() => { const url = preview?.url; return () => { if (url) URL.revokeObjectURL(url) } }, [preview?.url])
  useEffect(() => {
    if (!batch || !autoSelect || !batch.files.some(file => file.kind === 'sheet')) return
    const ready = batch.rows.filter(row => row.status === 'completo').map(row => row.item)
    setSelected(previous => previous.length === ready.length && previous.every((item, index) => item === ready[index]) ? previous : ready)
  }, [batch, autoSelect])
  useEffect(() => {
    if (!batch || batch.job.state !== 'processing') return
    const timer = window.setInterval(() => {
      void request<Batch>(`/evidence/batches/${batch.id}`).then(setBatch).catch(cause => setError((cause as Error).message))
    }, 600)
    return () => window.clearInterval(timer)
  }, [batch?.id, batch?.job.state])

  const filtered = useMemo(() => (batch?.rows || []).filter(row => {
    const text = `${row.item} ${row.plate} ${row.point}`.toLocaleLowerCase()
    return text.includes(filter.toLocaleLowerCase()) && (statusFilter === 'todos' || row.status === statusFilter)
  }), [batch, filter, statusFilter])
  const complete = useMemo(() => new Set((batch?.rows || []).filter(row => row.status === 'completo').map(row => row.item)), [batch])
  const pending = (batch?.rows || []).filter(row => row.status !== 'completo')
  const processing = batch?.job.state === 'processing'
  const conflictingFiles = (batch?.unlinked || []).filter(file => {
    const item = file.name.match(/^(\d+)[.\s_-]/)?.[1]
    return item && selected.includes(String(Number(item)))
  })
  const canUnify = Boolean(batch && selected.length && !busy && !processing && !conflictingFiles.length && selected.every(item => complete.has(item)))
  const unificationHint = !batch?.files.some(file => file.kind === 'sheet')
    ? 'Carga el inventario Excel para identificar los puntos SIAC.'
    : !complete.size
      ? pending.some(row => row.issues.some(issue => issue.includes('Revisar orientación')))
        ? 'Abre la planilla en “Ver evidencia” y confirma su orientación. Después revisa que la foto y el PDF estén asociados al mismo ítem.'
        : 'Todavía no hay procesos completos. Revisa la foto, la planilla y su asociación en la tabla de abajo.'
      : !selected.length
        ? 'Selecciona al menos un proceso completo en “Revisión por punto SIAC”.'
        : conflictingFiles.length
          ? 'Hay archivos del ítem seleccionado sin asociar. Asígnalos en “Archivos sin asociar” o retíralos.'
          : selected.some(item => !complete.has(item))
            ? 'La selección contiene un proceso pendiente. Corrige sus evidencias y vuelve a seleccionarlo.'
            : ''
  const canDownload = Boolean((batch?.job.state === 'ready' || batch?.job.state === 'partial') && !selectionDirty && selected.length && selected.length === batch.job.items.length && selected.every(item => batch.job.items.includes(item)))
  const processTitle = activity || (batch?.job.state === 'processing' ? 'Unificando documentos' : batch?.job.state === 'ready' ? 'Documento generado correctamente' : batch?.job.state === 'partial' ? 'Documentos parciales disponibles' : batch?.job.state === 'error' ? 'Error durante la consolidación' : !batch?.files.length ? 'Esperando archivos' : batch?.files.some(file => file.kind === 'sheet') ? `Registros completos: ${complete.size} · Registros pendientes: ${pending.length}` : 'Esperando inventario Excel')

  async function startBatch(): Promise<Batch> {
    if (batch) return batch
    const created = await request<Batch>('/evidence/batches', 'POST')
    sessionStorage.setItem('siac_evidence_batch', created.id)
    setBatch(created)
    return created
  }
  async function addFiles(kind: string, files: FileList | File[]) {
    // The browser clears a file input when its value is reset. Keep stable File objects
    // before awaiting the batch request, otherwise the live FileList becomes empty.
    const chosen = Array.from(files)
    if (!chosen.length || busy || processing || PAGES_DEMO) return
    const currentSheet = kind === 'sheet' ? batch?.files.find(file => file.kind === 'sheet') : undefined
    if (currentSheet) {
      if (chosen.length !== 1) { setFileErrors(previous => ({ ...previous, sheet: 'Selecciona un solo Excel para reemplazar el actual.' })); return }
      await replaceEvidence(currentSheet, chosen[0])
      return
    }
    setBusy(true); setError(''); setNotice(''); setActivity(kind === 'sheet' ? 'Analizando inventario' : 'Asociando evidencias')
    try {
      const current = await startBatch()
      for (const file of chosen) {
        try {
          setProgress(previous => ({ ...previous, [kind]: 0 }))
          const updated = await uploadFile(current.id, kind, file, value => setProgress(previous => ({ ...previous, [kind]: value })))
          setBatch(updated)
          setFileErrors(previous => { const next = { ...previous }; delete next[kind]; return next })
        } catch (cause) { setFileErrors(previous => ({ ...previous, [kind]: `${file.name}: ${(cause as Error).message}` })) }
      }
    } catch (cause) { setFileErrors(previous => ({ ...previous, [kind]: (cause as Error).message })) } finally { setBusy(false); setActivity(''); setProgress(previous => { const next = { ...previous }; delete next[kind]; return next }) }
  }
  async function replaceEvidence(existing: EvidenceFile, replacement: File) {
    if (!batch || busy || processing || PAGES_DEMO) return
    const kind = existing.kind
    setBusy(true); setError(''); setNotice(''); setActivity(`Reemplazando ${existing.name}`)
    setProgress(previous => ({ ...previous, [kind]: 0 }))
    try {
      const updated = await uploadFile(batch.id, kind, replacement, value => setProgress(previous => ({ ...previous, [kind]: value })), existing.id)
      setBatch(updated)
      setFileErrors(previous => { const next = { ...previous }; delete next[kind]; return next })
    } catch (cause) {
      setFileErrors(previous => ({ ...previous, [kind]: `No se reemplazó ${existing.name}. ${(cause as Error).message} El archivo anterior sigue cargado.` }))
    } finally {
      setBusy(false); setActivity(''); setProgress(previous => { const next = { ...previous }; delete next[kind]; return next })
    }
  }
  async function removeFile(file: EvidenceFile) {
    if (!batch) return
    try { setBatch(await request<Batch>(`/evidence/batches/${batch.id}/files/${file.id}`, 'DELETE')) } catch (cause) { setError((cause as Error).message) }
  }
  async function updateFile(file: EvidenceFile, change: Record<string, unknown>) {
    if (!batch) return
    try {
      const updated = await request<Batch>(`/evidence/batches/${batch.id}/files/${file.id}`, 'PATCH', change)
      setBatch(updated)
      setPreview(current => current?.file.id === file.id ? { ...current, file: updated.files.find(entry => entry.id === file.id) || file } : current)
    } catch (cause) { setError((cause as Error).message) }
  }
  async function openPreview(file: EvidenceFile, page = 0) {
    if (!batch) return
    try {
      const response = await apiResponse(`/evidence/batches/${batch.id}/files/${file.id}/preview?page=${page}`, 'GET')
      setPreview({ file, page, url: URL.createObjectURL(await response.blob()) })
    } catch (cause) { setError((cause as Error).message) }
  }
  async function saveMapping() {
    if (!batch) return
    try { setBatch(await request<Batch>(`/evidence/batches/${batch.id}/mapping`, 'POST', mapping)); setMappingOpen(false); setError('') } catch (cause) { setError((cause as Error).message) }
  }
  async function unify() {
    if (!batch || !canUnify) return
    setBusy(true); setError('')
    try {
      setBatch(await request<Batch>(`/evidence/batches/${batch.id}/unify`, 'POST', { items: selected }))
      setSelectionDirty(false)
    } catch (cause) { setError((cause as Error).message) } finally { setBusy(false) }
  }
  async function download(kind: 'pdf' | 'docx' | 'report' | 'report-pdf' | 'report-zip') {
    if (!batch || !canDownload) return
    setBusy(true); setError('')
    try {
      const response = await apiResponse(`/evidence/batches/${batch.id}/download/${kind}`, 'GET')
      const url = URL.createObjectURL(await response.blob())
      const link = document.createElement('a'); link.href = url; link.download = kind === 'report-zip' ? 'borradores-siac-por-punto.zip' : kind === 'report' ? 'borrador-visita-siac.docx' : kind === 'report-pdf' ? 'borrador-visita-siac.pdf' : `evidencias-siac.${kind}`; link.click(); setTimeout(() => URL.revokeObjectURL(url), 60000)
    } catch (cause) { setError((cause as Error).message) } finally { setBusy(false) }
  }
  async function uploadReportTemplate(file: File) {
    if (PAGES_DEMO || busy || processing) return
    if (!/\.docx?$/i.test(file.name)) { setReportError('Selecciona un formato Word .doc o .docx.'); return }
    if (HOSTED_DEMO && /\.doc$/i.test(file.name)) { setReportError('El servidor en línea no puede abrir .doc antiguo. En Word usa Archivo → Guardar como → Documento de Word (.docx) y sube la copia .docx.'); return }
    setReportBusy(true); setReportError('')
    try {
      const current = await startBatch()
      const form = new FormData(); form.append('file', file)
      const response = await apiResponse(`/evidence/batches/${current.id}/report-template`, 'POST', form)
      setBatch(await response.json() as Batch)
    } catch (cause) { setReportError((cause as Error).message) } finally { setReportBusy(false) }
  }
  async function downloadReport() {
    if (!batch || !reportItem || reportBusy) return
    if (!reportReviewed) { setReportError('Abre la planilla y confirma que corregiste lugar, fecha y asistentes.'); return }
    if (!reportDate || !reportPlace.trim() || attendees.some(person => !person.name.trim())) { setReportError('Completa lugar, fecha y el nombre de cada asistente antes de descargar.'); return }
    setReportBusy(true); setReportError('')
    try {
      const response = await apiResponse(`/evidence/batches/${batch.id}/reports/${encodeURIComponent(reportItem)}/docx`, 'POST', JSON.stringify({ place: reportPlace.trim(), date: reportDate, attendees: attendees.map(person => ({ name: person.name.trim(), role: person.role.trim(), department: person.department.trim() })) }), true)
      const url = URL.createObjectURL(await response.blob())
      const link = document.createElement('a'); link.href = url; link.download = `visita-siac-item-${reportItem}.docx`; link.click(); setTimeout(() => URL.revokeObjectURL(url), 60000)
    } catch (cause) { setReportError((cause as Error).message) } finally { setReportBusy(false) }
  }
  async function readReportSuggestions(item: string, batchId: string) {
    setReportBusy(true); setReportSuggestions(null); setReportReviewed(false)
    try {
      const response = await apiResponse(`/evidence/batches/${batchId}/reports/${encodeURIComponent(item)}/suggestions`, 'GET')
      const result = await response.json() as ReportSuggestions
      setReportSuggestions(result)
      if (result.date) setReportDate(result.date)
    } catch (cause) { setReportError((cause as Error).message) } finally { setReportBusy(false) }
  }
  function selectReportItem(item: string) {
    const review = batch?.report_reviews?.[item]
    setReportItem(item)
    setReportPlace(review?.place || '')
    setReportDate(review?.date || '')
    setReportTopic(review?.topic || '')
    setReportResponsible(review?.responsible || '')
    setAttendees(review?.attendees.length ? review.attendees : [{ name: '', role: '', department: '' }])
    setReportError(''); setReportSuggestions(null); setReportReviewed(Boolean(review))
  }
  async function saveInstitutionalReview() {
    if (!batch || !reportItem || reportBusy) return
    if (!reportReviewed) { setReportError('Revisa primero la planilla original y confirma los datos corregidos.'); return }
    setReportBusy(true); setReportError('')
    try {
      const review: ReportReview = {
        place: reportPlace.trim(), date: reportDate, topic: reportTopic.trim(), responsible: reportResponsible.trim(),
        attendees: attendees.filter(person => person.name.trim()).map(person => ({ name: person.name.trim(), role: person.role.trim(), department: person.department.trim() })),
      }
      const response = await apiResponse(`/evidence/batches/${batch.id}/reports/${encodeURIComponent(reportItem)}/review`, 'PUT', JSON.stringify(review), true)
      setBatch(await response.json() as Batch)
      setNotice(`Revisión guardada para el punto ${batch.rows.find(row => row.item === reportItem)?.point || reportItem}. Vuelve a unificar para incluir los cambios en el borrador.`)
      setSelectionDirty(true)
    } catch (cause) { setReportError((cause as Error).message) } finally { setReportBusy(false) }
  }
  async function resetProcess() {
    if (!batch || busy || processing || PAGES_DEMO) return
    if (!window.confirm('¿Restablecer el proceso? Se eliminarán los archivos y resultados de este lote para empezar de nuevo.')) return
    setBusy(true); setError(''); setNotice('')
    try {
      await apiResponse(`/evidence/batches/${batch.id}`, 'DELETE')
      sessionStorage.removeItem('siac_evidence_batch')
      setBatch(null); setSelected([]); setSelectionDirty(false); setAutoSelect(true); setPreview(null)
      setFilter(''); setStatusFilter('todos'); setMappingOpen(false)
      setMapping({ sheet: '', header_row: 1, item_col: 1, combined_col: 2, plate_col: 0, point_col: 0 })
      setProgress({}); setFileErrors({}); setActivity(''); setReportItem(''); setReportPlace(''); setReportDate(''); setReportTopic(''); setReportResponsible(''); setAttendees([{ name: '', role: '', department: '' }]); setReportError(''); setReportSuggestions(null); setReportReviewed(false)
      setNotice('Proceso restablecido. Ya puedes cargar un nuevo inventario y sus evidencias.')
    } catch (cause) { setError((cause as Error).message) } finally { setBusy(false) }
  }

  return <div className="evidence-page">
    <div className="evidence-heading"><div><p className="evidence-kicker">VICTORIA · GESTIÓN DE EQUIPOS</p><h1>Consolidador de evidencias</h1><p>Organiza el inventario, las fotografías y las planillas de entrega por punto SIAC.</p></div><span className="evidence-privacy">Archivos privados · lote temporal</span></div>
    {PAGES_DEMO && <div className="evidence-alert">Esta herramienta requiere el servidor de SIAC IA. La demo de GitHub Pages no procesa archivos.</div>}
    {error && <div className="evidence-alert" role="alert">{error}</div>}
    {notice && <div className="evidence-notice" role="status">{notice}</div>}
    <div className="evidence-zones">{zones.map(zone => {
      const loaded = batch?.files.filter(file => file.kind === zone.kind) || []
      return <section className="evidence-zone" key={zone.kind} onDragOver={event => event.preventDefault()} onDrop={event => { event.preventDefault(); void addFiles(zone.kind, event.dataTransfer.files) }}>
        <zone.icon size={27} /><h2>{zone.title}</h2><p>{zone.desc}</p>
        {(!loaded.length || zone.kind !== 'sheet') && <label className="evidence-upload"><UploadCloud size={17} /> {loaded.length ? 'Añadir más archivos' : 'Seleccionar archivos'}<input type="file" accept={zone.accept} multiple={zone.kind !== 'sheet'} disabled={busy || processing || PAGES_DEMO} onChange={event => { if (event.target.files) void addFiles(zone.kind, event.target.files); event.target.value = '' }} /></label>}
        <small>O arrastra aquí · máximo configurable por archivo y lote</small>
        {busy && progress[zone.kind] !== undefined && <div className="evidence-upload-progress" role="status">Subiendo archivo: {progress[zone.kind]}%<div className="evidence-process-track"><i style={{ width: `${progress[zone.kind]}%` }} /></div></div>}
        {!!loaded.length && <div className="evidence-uploaded" role="status"><strong><CheckCircle2 size={17} /> {loaded.length === 1 ? 'Archivo subido correctamente' : `${loaded.length} archivos subidos correctamente`}</strong>{loaded.map(file => <div className="evidence-uploaded-file" key={file.id}><span title={file.name}>{file.name}</span><label className="evidence-replace">Reemplazar<input type="file" accept={zone.accept} disabled={busy || processing || PAGES_DEMO} aria-label={`Reemplazar ${file.name}`} onChange={event => { const replacement = event.target.files?.[0]; if (replacement) void replaceEvidence(file, replacement); event.target.value = '' }} /></label></div>)}<small>¿Deseas reemplazar alguno de estos archivos? Usa Reemplazar junto a su nombre.</small></div>}
        {fileErrors[zone.kind] && <p className="evidence-error" role="alert">{fileErrors[zone.kind]}</p>}
      </section>
    })}</div>
    <section className="evidence-panel evidence-report-template"><div><h2>4 · FORMATO DE EQUIPOS SIAC</h2><p>Adjunta el documento FORMATO DE EQUIPOS SIAC. Al unificar, la plataforma coloca la localidad y la placa en Desarrollo, los asistentes en la tabla, y la foto y la planilla en los espacios señalados del Word. {HOSTED_DEMO ? 'En la plataforma en línea sube una copia .docx. Si tienes el archivo .doc antiguo, ábrelo en Word y usa Archivo → Guardar como → Documento de Word (.docx). La conversión ocurre en tu equipo; instalar Word allí no instala el conversor en FastAPI Cloud.' : 'Puedes subir un archivo .doc o .docx. Este equipo puede convertir el .doc si tiene Word o LibreOffice. Los datos que no pueda leer quedarán marcados para revisión.'}</p></div><label className="evidence-upload"><UploadCloud size={17} /> {batch?.report_template ? 'REEMPLAZAR FORMATO DE EQUIPOS SIAC' : 'ADJUNTAR FORMATO DE EQUIPOS SIAC'}<input type="file" accept={HOSTED_DEMO ? '.docx' : '.doc,.docx'} disabled={busy || reportBusy || processing || PAGES_DEMO} onChange={event => { const file = event.target.files?.[0]; if (file) void uploadReportTemplate(file); event.target.value = '' }} /></label>{batch?.report_template && <div className="evidence-uploaded" role="status"><strong><CheckCircle2 size={17} /> Formato de equipos SIAC cargado</strong><span>{batch.report_template.name}</span></div>}{reportError && <p className="evidence-error" role="alert">{reportError}</p>}</section>
    {batch?.report_template?.institutional && <>
      <div className="evidence-notice" role="status">Formato FOR-GD-040 detectado. La placa se coloca en Desarrollo. Revisa los datos de cada planilla aquí; los campos vacíos quedarán PENDIENTES y cada documento dirá BORRADOR. Si seleccionas varios puntos, descarga sus documentos separados en ZIP.</div>
      <section className="evidence-panel evidence-report-builder">
        <h2>Revisar datos del borrador institucional</h2>
        <p>Compara cada campo con la planilla escaneada. El OCR propone nombres, pero puede leer mal la letra manuscrita.</p>
        <label>Punto SIAC<select aria-label="Punto para revisar" value={reportItem} onChange={event => selectReportItem(event.target.value)}><option value="">Selecciona un punto…</option>{batch.rows.filter(row => row.status === 'completo').map(row => <option key={row.source_row} value={row.item}>{row.point} · placa {row.plate}</option>)}</select></label>
        {reportItem && <>
          <div className="evidence-actions"><button className="evidence-secondary" disabled={reportBusy} onClick={() => void readReportSuggestions(reportItem, batch.id)}>{reportBusy ? 'Leyendo planilla…' : 'Intentar lectura automática'}</button><button className="evidence-secondary" onClick={() => { const file = batch.rows.find(row => row.item === reportItem)?.attendance[0]; if (file) void openPreview(file) }}>Ver planilla original</button></div>
          {reportSuggestions && <div className="evidence-notice" role="status"><p>Lectura automática: {reportSuggestions.attendees.length} posibles asistentes. Verifica ortografía, cargo y dependencia antes de confirmar.</p>{reportSuggestions.warnings.map(message => <p key={message}>{message}</p>)}<button className="evidence-secondary" onClick={() => { setAttendees(reportSuggestions.attendees.length ? reportSuggestions.attendees.map(person => ({ name: person.name, role: '', department: '' })) : [{ name: '', role: '', department: '' }]); if (reportSuggestions.date) setReportDate(reportSuggestions.date); setReportReviewed(false) }}>Copiar sugerencias para corregir</button></div>}
          <div className="evidence-report-fields"><label>Lugar de la planilla<input value={reportPlace} onChange={event => { setReportPlace(event.target.value); setReportReviewed(false) }} /></label><label>Fecha de la planilla<input type="date" value={reportDate} onChange={event => { setReportDate(event.target.value); setReportReviewed(false) }} /></label><label>Tema de la planilla<input value={reportTopic} onChange={event => { setReportTopic(event.target.value); setReportReviewed(false) }} /></label><label>Responsable de la jornada<input value={reportResponsible} onChange={event => { setReportResponsible(event.target.value); setReportReviewed(false) }} /></label></div>
          <div className="evidence-report-attendees"><h3>Asistentes</h3>{attendees.map((person, index) => <div className="evidence-report-person" key={index}><input aria-label={`Nombre del asistente ${index + 1}`} placeholder="Nombre completo" value={person.name} onChange={event => { setReportReviewed(false); setAttendees(previous => previous.map((entry, i) => i === index ? { ...entry, name: event.target.value } : entry)) }} /><input aria-label={`Cargo del asistente ${index + 1}`} placeholder="Cargo o rol" value={person.role} onChange={event => { setReportReviewed(false); setAttendees(previous => previous.map((entry, i) => i === index ? { ...entry, role: event.target.value } : entry)) }} /><input aria-label={`Dependencia del asistente ${index + 1}`} placeholder="Dependencia" value={person.department} onChange={event => { setReportReviewed(false); setAttendees(previous => previous.map((entry, i) => i === index ? { ...entry, department: event.target.value } : entry)) }} /><button className="evidence-icon" aria-label={`Quitar asistente ${index + 1}`} disabled={attendees.length === 1} onClick={() => { setReportReviewed(false); setAttendees(previous => previous.filter((_, i) => i !== index)) }}><X size={16} /></button></div>)}<button className="evidence-secondary" onClick={() => { setReportReviewed(false); setAttendees(previous => [...previous, { name: '', role: '', department: '' }]) }}>Añadir asistente</button></div>
          <label className="evidence-confirm"><input type="checkbox" checked={reportReviewed} onChange={event => setReportReviewed(event.target.checked)} /> Comparé y corregí estos datos con la planilla original.</label>
          <button className="evidence-primary" disabled={reportBusy} onClick={() => void saveInstitutionalReview()}>Guardar revisión del punto</button>
          {batch.report_reviews?.[reportItem] && <p className="evidence-notice" role="status">Revisión guardada. Si modificas los campos, vuelve a guardarlos antes de unificar.</p>}
          {reportError && <p className="evidence-error" role="alert">{reportError}</p>}
        </>}
      </section>
    </>}
    <section className="evidence-panel"><div className="evidence-panel-head"><div><h2>Archivos del lote</h2><p>{batch?.files.length || 0} archivos · {batch?.rows.length || 0} registros</p></div><button className="evidence-secondary evidence-reset-button" disabled={!batch || busy || processing || PAGES_DEMO} onClick={() => void resetProcess()}><RotateCw size={16} /> Restablecer proceso</button></div>
      <div className="evidence-unify">
        <div className="evidence-actions">
          <button className="evidence-primary evidence-unify-button" disabled={!canUnify} onClick={() => void unify()}><CheckCircle2 size={18} /> UNIFICAR ARCHIVOS</button>
          <button className="evidence-secondary evidence-word-button" disabled={busy || !canDownload} onClick={() => void download('docx')}><Download size={17} /> DESCARGAR WORD DE EVIDENCIAS</button>
          <button className="evidence-secondary evidence-word-button" disabled={busy || !canDownload || selected.length !== 1 || !batch?.job.report_ready} onClick={() => void download('report')}><Download size={17} /> DESCARGAR BORRADOR WORD (.docx)</button>
          <button className="evidence-secondary evidence-pdf-button" disabled={busy || !canDownload} onClick={() => void download('pdf')}><Download size={17} /> DESCARGAR PDF DE EVIDENCIAS</button>
          <button className="evidence-secondary evidence-pdf-button" disabled={busy || !canDownload || selected.length !== 1 || !batch?.job.report_pdf_ready} onClick={() => void download('report-pdf')}><Download size={17} /> DESCARGAR BORRADOR PDF</button>
          <button className="evidence-secondary" disabled={busy || !canDownload || !batch?.job.report_zip_ready} onClick={() => void download('report-zip')}><Download size={17} /> DESCARGAR BORRADORES POR PUNTO (.zip)</button>
        </div>
        <p className="evidence-selection-summary">Se unirán <strong>{selected.length} procesos completos</strong> de {batch?.rows.length || 0} registros. {pending.length > 0 && `${pending.length} requieren atención.`} {!!batch?.unlinked.length && `${batch.unlinked.length} archivos siguen sin asociar.`}</p>
        {unificationHint && <p className="evidence-error" role="status">{unificationHint}</p>}{error && <p className="evidence-error" role="alert">{error}</p>}
        <div className="evidence-process" aria-live="polite"><div className="evidence-process-label"><strong>{processTitle}</strong><span>{batch?.job.progress || 0}%</span></div><div className="evidence-process-track" role="progressbar" aria-label="Avance de unificación" aria-valuemin={0} aria-valuemax={100} aria-valuenow={batch?.job.progress || 0}><i style={{ width: `${batch?.job.progress || 0}%` }} /></div>{processing && <small>{batch?.job.message}</small>}{(batch?.job.state === 'ready' || batch?.job.state === 'partial') && !canDownload && <small>La selección cambió. Pulsa UNIFICAR ARCHIVOS para generar los nuevos documentos.</small>}{(batch?.job.state === 'ready' || batch?.job.state === 'partial') && canDownload && <small>Las evidencias están listas. {batch.job.report_ready && (batch.job.report_zip_ready ? 'Descarga los borradores por punto en ZIP.' : 'Revisa el borrador Word antes de usarlo.')}</small>}{batch?.job.report_error && <small className="evidence-error">{batch.job.report_error}</small>}{batch?.job.state === 'error' && <small className="evidence-error">{batch.job.message}</small>}{!batch?.files.some(file => file.kind === 'sheet') && <small>Necesitas el archivo maestro Excel para identificar los puntos SIAC.</small>}</div>
      </div>
      {!!pending.length && <details className="evidence-pending"><summary>Registros pendientes: {pending.length} · Ver evidencias faltantes</summary><ul>{pending.map(row => <li key={`${row.item}-${row.source_row}`}>{missingEvidence(row)}</li>)}</ul></details>}
      {!!batch?.files.length && <div className="evidence-files">{batch.files.map(file => <div className="evidence-file" key={file.id}><span className="evidence-file-icon">{file.kind === 'sheet' ? <FileSpreadsheet /> : file.kind === 'photo' ? <FileImage /> : <FileText />}</span><div><strong>{file.name}</strong><small>{file.kind === 'sheet' ? 'Inventario' : file.kind === 'photo' ? 'Fotografía' : `${file.pages} página(s)`} · {(file.bytes / 1048576).toFixed(2)} MB {file.issue ? `· ${file.issue}` : ''}</small></div>{file.kind !== 'sheet' && <button className="evidence-icon" title="Vista previa" onClick={() => void openPreview(file)}>Ver</button>}<button className="evidence-icon" title="Retirar archivo" onClick={() => void removeFile(file)}><X size={16} /></button></div>)}</div>}
      {batch?.files.some(file => file.kind === 'sheet') && <button className="evidence-text-button" onClick={() => { const sheet = batch.files.find(file => file.kind === 'sheet'); setMapping({ ...mapping, sheet: batch.sheet_mapping?.sheet || sheet?.sheets?.[0] || '' }); setMappingOpen(!mappingOpen) }}>Seleccionar hoja y columnas manualmente</button>}
      {mappingOpen && <div className="evidence-mapping"><label>Hoja<select value={mapping.sheet} onChange={event => setMapping({ ...mapping, sheet: event.target.value })}>{batch?.files.find(file => file.kind === 'sheet')?.sheets?.map(sheet => <option key={sheet}>{sheet}</option>)}</select></label>{(['header_row', 'item_col', 'combined_col', 'plate_col', 'point_col'] as const).map(key => <label key={key}>{({ header_row: 'Fila de encabezados', item_col: 'Columna ítem', combined_col: 'Columna placa_punto', plate_col: 'Columna placa', point_col: 'Columna punto' })[key]}<input type="number" min={key === 'header_row' ? 1 : 0} value={mapping[key]} onChange={event => setMapping({ ...mapping, [key]: Number(event.target.value) })} /></label>)}<button className="evidence-primary" onClick={() => void saveMapping()}>Aplicar columnas</button></div>}
    </section>
    <section className="evidence-panel"><div className="evidence-panel-head"><div><h2>Revisión por punto SIAC</h2><p>La asociación requiere coincidencia exacta de ítem y nombre del punto, sin importar tildes o separadores.</p></div><span>{selected.length} seleccionados</span></div>
      <div className="evidence-toolbar"><input aria-label="Filtrar registros" placeholder="Buscar ítem, placa o punto…" value={filter} onChange={event => setFilter(event.target.value)} /><select aria-label="Filtrar estado" value={statusFilter} onChange={event => setStatusFilter(event.target.value)}>{['todos', 'completo', 'faltan fotos', 'falta planilla', 'faltan ambos', 'requiere revisión'].map(value => <option key={value}>{value}</option>)}</select><button className="evidence-secondary" disabled={busy || processing} onClick={() => { setAutoSelect(true); setSelected(batch?.rows.filter(row => row.status === 'completo').map(row => row.item) || []); setSelectionDirty(true) }}>Seleccionar todos los completos</button><button className="evidence-secondary" disabled={busy || processing} onClick={() => { setAutoSelect(false); setSelected(filtered.filter(row => row.status === 'completo').map(row => row.item)); setSelectionDirty(true) }}>Seleccionar completos visibles</button></div>
      <div className="evidence-table-wrap"><table><thead><tr><th>Elegir</th><th>{batch?.sheet_mapping?.item_col ? 'Ítem' : 'Consecutivo'}</th><th>Placa</th><th>Punto SIAC</th><th>Fotos</th><th>PDF</th><th>Estado</th><th>Revisar</th></tr></thead><tbody>{filtered.map(row => <tr key={`${row.item}-${row.source_row}`}><td><input type="checkbox" aria-label={`Seleccionar ítem ${row.item}`} checked={selected.includes(row.item)} disabled={row.status !== 'completo' || processing} onChange={event => { setAutoSelect(false); setSelected(previous => event.target.checked ? [...previous, row.item] : previous.filter(item => item !== row.item)); setSelectionDirty(true) }} /></td><td>{batch?.sheet_mapping?.item_col ? row.item : row.source_row - (batch?.sheet_mapping?.header_row || 1)}</td><td>{row.plate}</td><td>{row.point}</td><td>{row.photos.length}</td><td>{row.attendance.length}</td><td><span className={`evidence-status ${row.status === 'completo' ? 'ok' : 'warn'}`}>{row.status}</span></td><td><div className="evidence-row-review">{row.issues.length > 0 && <span>{row.issues.join(', ')}</span>}{(row.photos.length > 0 || row.attendance.length > 0) && <button className="evidence-text-button" onClick={() => { const file = [...row.photos, ...row.attendance].find(entry => entry.issue) || row.attendance[0] || row.photos[0]; if (file) void openPreview(file) }}>Ver evidencia</button>}</div></td></tr>)}</tbody></table></div>
      {!!batch?.unlinked.length && <div className="evidence-unlinked"><h3>Archivos sin asociar · {batch.unlinked.length}</h3><p>El nombre no coincide exactamente con el ítem y el punto del Excel. Asigna cada archivo al registro correcto o corrige su nombre y vuelve a cargarlo. Si un ítem aparece repetido, corrige primero el inventario para evitar cruces ambiguos.</p>{batch.unlinked.map(file => <div key={file.id}><span>{file.name}</span><select aria-label={`Asociar ${file.name}`} value="" onChange={event => void updateFile(file, { linked_item: event.target.value })}><option value="">Asignar a un ítem…</option>{batch.rows.filter(row => row.item && !row.issues.includes('Ítem duplicado')).map(row => <option key={row.source_row} value={row.item}>{row.item} · {row.point}</option>)}</select><button className="evidence-icon" onClick={() => void removeFile(file)}><Trash2 size={16} /></button></div>)}</div>}
    </section>
    {!batch?.report_template?.institutional && <section className="evidence-panel evidence-report-builder"><div><h2>Informe Word por punto SIAC</h2><p>Consulta la planilla PDF y confirma los datos escritos a mano antes de generar el informe. La planilla original se anexará al Word.</p></div><label>Punto con planilla<select value={reportItem} onChange={event => { const item = event.target.value; const row = batch?.rows.find(row => row.item === item); setReportItem(item); setReportPlace(row ? `Punto SIAC ${row.point}` : ''); setReportDate(''); setAttendees([{ name: '', role: '', department: '' }]); setReportError(''); setReportSuggestions(null); setReportReviewed(false) }}><option value="">Selecciona un punto…</option>{batch?.rows.filter(row => row.item && row.attendance.length && batch.rows.filter(other => other.item === row.item).length === 1).map(row => <option key={row.source_row} value={row.item}>{row.item} · {row.point}</option>)}</select></label>{reportItem && <><div className="evidence-report-fields"><label>Lugar<input value={reportPlace} onChange={event => { setReportPlace(event.target.value); setReportReviewed(false) }} /></label><label>Fecha<input type="date" value={reportDate} onChange={event => { setReportDate(event.target.value); setReportReviewed(false) }} /></label></div><div className="evidence-report-attendees"><h3>Asistentes</h3>{attendees.map((person, index) => <div className="evidence-report-person" key={index}><input aria-label={`Nombre del asistente ${index + 1}`} placeholder="Nombre completo" value={person.name} onChange={event => { setReportReviewed(false); setAttendees(previous => previous.map((entry, i) => i === index ? { ...entry, name: event.target.value } : entry)) }} /><input aria-label={`Cargo del asistente ${index + 1}`} placeholder="Cargo o rol" value={person.role} onChange={event => { setReportReviewed(false); setAttendees(previous => previous.map((entry, i) => i === index ? { ...entry, role: event.target.value } : entry)) }} /><input aria-label={`Dependencia del asistente ${index + 1}`} placeholder="Dependencia" value={person.department} onChange={event => { setReportReviewed(false); setAttendees(previous => previous.map((entry, i) => i === index ? { ...entry, department: event.target.value } : entry)) }} /><button className="evidence-icon" aria-label={`Quitar asistente ${index + 1}`} disabled={attendees.length === 1} onClick={() => { setReportReviewed(false); setAttendees(previous => previous.filter((_, i) => i !== index)) }}><X size={16} /></button></div>)}<button className="evidence-secondary" onClick={() => { setReportReviewed(false); setAttendees(previous => [...previous, { name: '', role: '', department: '' }]) }}>Añadir asistente</button></div><div className="evidence-actions"><button className="evidence-secondary" onClick={() => { const file = batch?.rows.find(row => row.item === reportItem)?.attendance[0]; if (file) void openPreview(file) }}>Ver planilla de asistencia</button><button className="evidence-primary" disabled={!batch?.report_template || reportBusy} onClick={() => void downloadReport()}><Download size={17} /> Descargar informe Word</button></div>{!batch?.report_template && <small>Sube el formato Word para habilitar la descarga.</small>}</>}</section>}
    {!batch?.report_template?.institutional && reportItem && <section className="evidence-panel evidence-report-review">
      <h2>Lectura de la planilla y revisión</h2>
      <button className="evidence-secondary" disabled={reportBusy} onClick={() => batch && void readReportSuggestions(reportItem, batch.id)}>{reportBusy ? 'Leyendo planilla…' : 'Intentar leer la planilla automáticamente'}</button>
      {reportSuggestions && <><p>Posibles asistentes: {reportSuggestions.attendees.length}. Todos requieren revisión.</p>
        {reportSuggestions.warnings.map(message => <p className="evidence-alert" key={message}>{message}</p>)}
        {reportSuggestions.attendees.length > 0 && <><ul>{reportSuggestions.attendees.map((person, index) => <li key={`${person.name}-${index}`}>{person.name} <strong>· Por confirmar</strong></li>)}</ul><button className="evidence-secondary" onClick={() => { setAttendees(reportSuggestions.attendees.map(person => ({ name: person.name, role: '', department: '' }))); setReportReviewed(false) }}>Copiar sugerencias al formulario</button></>}
        {reportSuggestions.date && <p>Fecha sugerida: {reportSuggestions.date}. Confírmala en la planilla.</p>}
      </>}
      <label className="evidence-confirm"><input type="checkbox" checked={reportReviewed} onChange={event => setReportReviewed(event.target.checked)} /> Revisé la planilla original y corregí lugar, fecha y asistentes.</label>
      {reportError && <p className="evidence-error" role="alert">{reportError}</p>}
    </section>}
    {preview && <div className="evidence-modal" role="dialog" aria-modal="true" aria-label={`Vista previa de ${preview.file.name}`}><div className="evidence-preview"><header><div><strong>{preview.file.name}</strong><small>{preview.file.kind === 'attendance' ? `Página ${preview.page + 1} de ${preview.file.pages}` : 'Fotografía'}</small></div><button onClick={() => setPreview(null)} aria-label="Cerrar vista previa"><X /></button></header><div className="evidence-preview-image"><img src={preview.url} alt={`Vista previa de ${preview.file.name}`} /></div><footer>{preview.file.kind === 'attendance' && <><button disabled={preview.page === 0} onClick={() => void openPreview(preview.file, preview.page - 1)}>Anterior</button><button disabled={preview.page + 1 >= (preview.file.pages || 0)} onClick={() => void openPreview(preview.file, preview.page + 1)}>Siguiente</button></>}<button onClick={async () => { if (!batch) return; const angle = preview.file.kind === 'attendance' ? preview.file.rotations?.[preview.page] || 0 : preview.file.rotation || 0; const updated = await request<Batch>(`/evidence/batches/${batch.id}/files/${preview.file.id}`, 'PATCH', { rotation: (angle + 90) % 360, ...(preview.file.kind === 'attendance' ? { page: preview.page } : {}) }); setBatch(updated); const file = updated.files.find(item => item.id === preview.file.id) || preview.file; const response = await apiResponse(`/evidence/batches/${batch.id}/files/${file.id}/preview?page=${preview.page}`, 'GET'); setPreview({ file, page: preview.page, url: URL.createObjectURL(await response.blob()) }) }}><RotateCw size={16} /> Girar 90°</button>{preview.file.issue === 'Revisar orientación' && <button onClick={() => void updateFile(preview.file, { rotation: preview.file.rotations?.[preview.page] || 0, page: preview.page })}>Confirmar orientación</button>}<select aria-label="Reasignar archivo" value={preview.file.linked_item || ''} onChange={event => void updateFile(preview.file, { linked_item: event.target.value })}><option value="">Asociación automática</option>{batch?.rows.map(row => <option key={row.item} value={row.item}>{row.item} · {row.point}</option>)}</select><button onClick={() => void updateFile(preview.file, { linked_item: '' })}>Desvincular</button><button onClick={() => void updateFile(preview.file, { order: (preview.file.order || 0) - 1 })}>Subir orden</button><button onClick={() => void updateFile(preview.file, { order: (preview.file.order || 0) + 1 })}>Bajar orden</button></footer></div></div>}
    <p className="evidence-footer"><CheckCircle2 size={15} /> Los originales permanecen intactos. El lote vence automáticamente y puede eliminarse en cualquier momento.</p>
  </div>
}
