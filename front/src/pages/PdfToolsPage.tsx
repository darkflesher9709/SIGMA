import { useEffect, useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import { ArrowDownToLine, ArrowUpFromLine, Combine, FileImage, FileLock2, FileMinus2, FileOutput, FileText, GripVertical, Images, ListOrdered, LockOpen, PenLine, RotateCw, Scissors, Shrink, Stamp, Trash2, Type } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { request, uploadPdf } from '../services/api'
import SignatureInput from './SignatureInput'
import { HOSTED_DEMO, PAGES_DEMO } from '../pages-mode'
import './pdf-tools.css'
import './pdf-colors.css'
import './signature-options.css'

type Operation = { id: string; title: string; description: string; icon: LucideIcon; color: string; multiple?: boolean; images?: boolean; accept?: string }
type SelectedFile = { id: string; file: File }

const TOOLS: Operation[] = [
  { id: 'word-to-pdf', title: 'Word a PDF', description: 'Convierte DOC o DOCX con LibreOffice local.', icon: FileText, color: '#60a5fa', multiple: true, accept: '.doc,.docx' },
  { id: 'excel-to-pdf', title: 'Excel a PDF', description: 'Convierte XLS o XLSX con LibreOffice local.', icon: FileText, color: '#4ade80', multiple: true, accept: '.xls,.xlsx' },
  { id: 'powerpoint-to-pdf', title: 'PowerPoint a PDF', description: 'Convierte PPT o PPTX con LibreOffice local.', icon: FileText, color: '#fb923c', multiple: true, accept: '.ppt,.pptx' },
  { id: 'pdf-to-word', title: 'PDF a Word', description: 'Extrae texto seleccionable a un DOCX editable.', icon: FileText, color: '#60a5fa' },
  { id: 'pdf-to-excel', title: 'PDF a Excel', description: 'Extrae tablas detectadas a un XLSX editable.', icon: FileText, color: '#4ade80' },
  { id: 'pdf-to-powerpoint', title: 'PDF a PowerPoint', description: 'Crea una diapositiva visual por página.', icon: FileText, color: '#fb923c' },
  { id: 'unir', title: 'Unir PDF', description: 'Combina documentos en el orden elegido.', icon: Combine, color: '#fb7185', multiple: true },
  { id: 'dividir', title: 'Dividir PDF', description: 'Guarda cada página como PDF en un ZIP.', icon: Scissors, color: '#fb923c' },
  { id: 'extraer', title: 'Extraer páginas', description: 'Crea un PDF con las páginas indicadas.', icon: FileOutput, color: '#a78bfa' },
  { id: 'eliminar-paginas', title: 'Eliminar páginas', description: 'Quita páginas concretas del documento.', icon: FileMinus2, color: '#f472b6' },
  { id: 'ordenar-paginas', title: 'Ordenar páginas', description: 'Define un nuevo orden para todas las páginas.', icon: ListOrdered, color: '#818cf8' },
  { id: 'rotar', title: 'Rotar páginas', description: 'Gira todas las páginas del documento.', icon: RotateCw, color: '#38bdf8' },
  { id: 'optimizar', title: 'Optimizar PDF', description: 'Intenta reducir el tamaño del archivo.', icon: Shrink, color: '#a3e635' },
  { id: 'marca-de-agua', title: 'Marca de agua', description: 'Añade texto visible a cada página.', icon: Stamp, color: '#c084fc' },
  { id: 'firmar', title: 'Firmar PDF', description: 'Añade tu firma visible al documento.', icon: PenLine, color: '#f472b6' },
  { id: 'proteger', title: 'Proteger PDF', description: 'Añade una contraseña AES de 256 bits.', icon: FileLock2, color: '#fbbf24' },
  { id: 'desbloquear', title: 'Desbloquear PDF', description: 'Retira una contraseña que conozcas.', icon: LockOpen, color: '#2dd4bf' },
  { id: 'imagenes-a-pdf', title: 'Imágenes a PDF', description: 'Convierte JPG, PNG o WebP en un PDF.', icon: Images, color: '#4ade80', multiple: true, images: true },
  { id: 'pdf-a-imagenes', title: 'PDF a PNG', description: 'Descarga páginas PNG en un ZIP.', icon: FileImage, color: '#facc15' },
  { id: 'pdf-a-jpg', title: 'PDF a JPG', description: 'Descarga páginas JPG en un ZIP.', icon: FileImage, color: '#fb923c' },
  { id: 'pdf-a-texto', title: 'PDF a texto', description: 'Extrae texto seleccionable a un TXT.', icon: Type, color: '#94a3b8' },
]

function SortableFile({ item, onRemove, onMove }: { item: SelectedFile; onRemove: () => void; onMove: (source: string, target: string) => void }) {
  return <div className="pdf-file-row" draggable onDragStart={event => event.dataTransfer.setData('text/plain', item.id)} onDragOver={event => event.preventDefault()} onDrop={event => { event.preventDefault(); onMove(event.dataTransfer.getData('text/plain'), item.id) }}>
    <span className="pdf-grip" aria-label={`Arrastra para mover ${item.file.name}`}><GripVertical size={18} /></span>
    <FileText size={19} className="pdf-file-icon" /><div className="pdf-file-name"><strong title={item.file.name}>{item.file.name}</strong><small>{(item.file.size / 1024 / 1024).toFixed(2)} MB</small></div>
    <button type="button" className="pdf-remove" onClick={onRemove} aria-label={`Quitar ${item.file.name}`}><Trash2 size={17} /></button>
  </div>
}

function PdfPreview({ file }: { file: File | undefined }) {
  const [url, setUrl] = useState('')
  useEffect(() => {
    if (!file || !file.name.toLowerCase().endsWith('.pdf')) { setUrl(''); return }
    const objectUrl = URL.createObjectURL(file)
    setUrl(objectUrl)
    return () => URL.revokeObjectURL(objectUrl)
  }, [file])
  if (!file || !file.name.toLowerCase().endsWith('.pdf')) return null
  return <div className="pdf-preview"><div><strong>Vista previa</strong><small>Documento local</small></div>{url && <iframe src={url} title={`Vista previa de ${file.name}`} style={{ width: '100%', height: 560, border: '1px solid var(--line)', borderRadius: 8 }} />}</div>
}

export default function PdfToolsPage() {
  const [tool, setTool] = useState(TOOLS[0])
  const [files, setFiles] = useState<SelectedFile[]>([])
  const [pages, setPages] = useState('')
  const [degrees, setDegrees] = useState('90')
  const [password, setPassword] = useState('')
  const [watermark, setWatermark] = useState('')
  const [signatureFile, setSignatureFile] = useState<File | null>(null)
  const [pageNumber, setPageNumber] = useState('1')
  const [position, setPosition] = useState('abajo-derecha')
  const [signatureWidth, setSignatureWidth] = useState('55')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [libreOfficeReady, setLibreOfficeReady] = useState<boolean | null>(null)
  const requiresLibreOffice = tool.id.endsWith('-to-pdf')
  const conversionUnavailable = requiresLibreOffice && libreOfficeReady === false
  const inputRef = useRef<HTMLInputElement>(null)
  const workspaceRef = useRef<HTMLDivElement>(null)

  useEffect(() => { if (PAGES_DEMO) return; request<{ libreoffice: boolean }>('/pdf/capabilities').then(result => setLibreOfficeReady(result.libreoffice)).catch(() => setLibreOfficeReady(null)) }, [])

  function chooseTool(next: Operation) { setTool(next); setFiles([]); setPages(''); setPassword(''); setWatermark(''); setSignatureFile(null); setPageNumber('1'); setPosition('abajo-derecha'); setSignatureWidth('55'); setError(''); setMessage(''); requestAnimationFrame(() => workspaceRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })) }
  function addFiles(input: FileList | File[]) {
    const incoming = Array.from(input)
    const valid = incoming.filter(file => tool.accept ? tool.accept.split(',').some(ext => file.name.toLowerCase().endsWith(ext)) : tool.images ? /\.(png|jpe?g|webp)$/i.test(file.name) : /\.pdf$/i.test(file.name))
    if (valid.length !== incoming.length) { setError(tool.accept ? `Selecciona archivos ${tool.accept.toUpperCase()}.` : tool.images ? 'Selecciona imágenes JPG, PNG o WebP.' : 'Selecciona archivos PDF.'); return }
    const next = tool.multiple ? [...files, ...valid.map(file => ({ id: crypto.randomUUID(), file }))] : valid.slice(0, 1).map(file => ({ id: crypto.randomUUID(), file }))
    if (next.length > 200 || next.some(item => item.file.size > 25 * 1024 * 1024) || next.reduce((sum, item) => sum + item.file.size, 0) > 100 * 1024 * 1024) { setError('Límite: 25 MB por archivo, 100 MB en total y 200 archivos.'); return }
    setFiles(next); setError(''); setMessage('')
  }
  function reorder(source: string, target: string) {
    if (!source || source === target) return
    setFiles(current => { const from = current.findIndex(item => item.id === source); const to = current.findIndex(item => item.id === target); if (from < 0 || to < 0) return current; const next = [...current]; next.splice(to, 0, next.splice(from, 1)[0]); return next })
  }
  async function process() {
    if (PAGES_DEMO) { setError('Para procesar documentos se necesita el backend de SIAC IA. Esta página pública solo muestra la interfaz.'); return }
    if (conversionUnavailable) { setError('Esta conversión necesita LibreOffice en el servidor y aún no está disponible.'); return }
    if (files.length < (tool.id === 'unir' ? 2 : 1)) { setError(tool.id === 'unir' ? 'Selecciona al menos dos PDF.' : 'Selecciona un archivo.'); return }
    if (tool.id === 'firmar' && !signatureFile) { setError('Dibuja tu firma o carga una imagen de firma.'); return }
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await uploadPdf(tool.id, files.map(item => item.file), { pages, degrees, password, watermark, page_number: pageNumber, position, signature_width: signatureWidth }, tool.id === 'firmar' ? signatureFile : null)
      const url = URL.createObjectURL(result.blob)
      const link = document.createElement('a')
      link.href = url; link.download = result.filename; document.body.appendChild(link); link.click(); link.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
      setMessage(`Archivo listo: ${result.filename}`)
      setPassword('')
    } catch (cause) { setError((cause as Error).message) } finally { setBusy(false) }
  }
  return <div className="pdf-page"><div className="page-heading"><div><div className="eyebrow"><FileText size={15} /> SIAC IA PDF TOOLS</div><h1>Centro de gestión documental</h1><p>{PAGES_DEMO ? 'Explora las herramientas. El procesamiento requiere el servidor de SIAC IA.' : HOSTED_DEMO ? 'Procesa archivos de prueba en el servidor y descarga el resultado.' : 'Procesa tus archivos en este equipo y descarga el resultado.'}</p></div><span className="pdf-local-badge">{PAGES_DEMO ? 'Vista de demostración' : HOSTED_DEMO ? 'Procesamiento en servidor' : 'Procesamiento local'}</span></div>
    <div className="pdf-tools-grid">{TOOLS.map(option => <button type="button" key={option.id} aria-pressed={tool.id === option.id} className={`pdf-tool-card ${tool.id === option.id ? 'selected' : ''}`} style={{ '--tool-color': option.color } as CSSProperties} onClick={() => chooseTool(option)}><span><option.icon size={22} strokeWidth={2.2} /></span><strong>{option.title}</strong><small>{option.description}</small></button>)}</div>
    <div ref={workspaceRef} className="pdf-workspace" style={{ '--tool-color': tool.color } as CSSProperties}><section className="panel pdf-work-panel"><div className="panel-head"><div><h3>{tool.title}</h3><p>{tool.description}</p></div><tool.icon size={22} color={tool.color} /></div>
      <input ref={inputRef} className="pdf-hidden-input" type="file" accept={tool.accept || (tool.images ? 'image/png,image/jpeg,image/webp' : 'application/pdf,.pdf')} multiple={tool.multiple} onChange={event => { if (event.target.files) addFiles(event.target.files); event.target.value = '' }} />
      <div className="pdf-dropzone" role="button" tabIndex={0} onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') inputRef.current?.click() }} onClick={() => inputRef.current?.click()} onDragOver={event => event.preventDefault()} onDrop={event => { event.preventDefault(); addFiles(event.dataTransfer.files) }}><ArrowUpFromLine size={26} /><strong>Arrastra archivos aquí</strong><span>o haz clic para seleccionarlos</span><small>{tool.accept ? tool.accept.toUpperCase() : tool.images ? 'JPG, PNG y WebP' : 'PDF'} · 25 MB por archivo</small></div>
      {files.length > 0 && <><div className="pdf-list-heading"><strong>Archivos seleccionados ({files.length})</strong>{tool.multiple && <small>Arrastra para cambiar el orden</small>}</div><div className="pdf-file-list">{files.map(item => <SortableFile key={item.id} item={item} onMove={reorder} onRemove={() => setFiles(current => current.filter(file => file.id !== item.id))} />)}</div></>}
      {['extraer', 'eliminar-paginas', 'ordenar-paginas'].includes(tool.id) && <label className="pdf-option">{tool.id === 'extraer' ? 'Páginas a extraer' : tool.id === 'eliminar-paginas' ? 'Páginas a eliminar' : 'Nuevo orden de todas las páginas'}<input value={pages} onChange={event => setPages(event.target.value)} placeholder={tool.id === 'ordenar-paginas' ? 'Ejemplo para 3 páginas: 3,1,2' : 'Ejemplo: 1-3,5'} /><small>{tool.id === 'ordenar-paginas' ? 'Incluye todas las páginas una sola vez.' : 'Separa páginas y rangos con comas.'}</small></label>}
      {tool.id === 'rotar' && <label className="pdf-option">Rotación<select value={degrees} onChange={event => setDegrees(event.target.value)}><option value="90">90°</option><option value="180">180°</option><option value="270">270°</option></select></label>}
      {(tool.id === 'proteger' || tool.id === 'desbloquear') && <label className="pdf-option">{tool.id === 'proteger' ? 'Nueva contraseña (mínimo 8 caracteres)' : 'Contraseña actual'}<input type="password" value={password} onChange={event => setPassword(event.target.value)} autoComplete="off" /></label>}
      {tool.id === 'marca-de-agua' && <label className="pdf-option">Texto de la marca de agua<input value={watermark} onChange={event => setWatermark(event.target.value)} maxLength={80} placeholder="Ejemplo: BORRADOR" /></label>}
      {tool.id === 'firmar' && <><SignatureInput onChange={setSignatureFile} onError={setError} /><div className="signature-options"><label className="pdf-option">Página<input type="number" min="1" step="1" value={pageNumber} onChange={event => setPageNumber(event.target.value)} /></label><label className="pdf-option">Posición<select value={position} onChange={event => setPosition(event.target.value)}><option value="abajo-derecha">Abajo a la derecha</option><option value="abajo-izquierda">Abajo a la izquierda</option><option value="arriba-derecha">Arriba a la derecha</option><option value="arriba-izquierda">Arriba a la izquierda</option></select></label><label className="pdf-option">Ancho de firma (mm)<input type="number" min="25" max="100" step="1" value={signatureWidth} onChange={event => setSignatureWidth(event.target.value)} /></label></div></>}
      {conversionUnavailable && <div className="info-banner" role="status">{HOSTED_DEMO ? 'Esta conversión requiere LibreOffice y aún no está disponible en este servidor.' : 'Esta conversión requiere LibreOffice local. Configura LIBREOFFICE_PATH con la ruta de soffice.exe y reinicia el backend.'}</div>}
      {error && <div className="error-banner" role="alert">{error}</div>}{message && <div className="pdf-success" role="status">{message}</div>}
      <button className="primary-button pdf-process" type="button" onClick={() => void process()} disabled={busy || PAGES_DEMO || conversionUnavailable}><ArrowDownToLine size={18} /> {busy ? 'Procesando…' : conversionUnavailable ? 'Conversión no disponible' : 'Procesar y descargar'}</button>
      <p className="pdf-privacy">Los archivos se procesan en memoria y no se guardan en el servidor. Utiliza solo documentos autorizados.</p>
    </section><section className="panel pdf-preview-panel"><div className="panel-head"><div><h3>Documento</h3><p>Comprueba el archivo antes de procesarlo</p></div></div>{files[0] ? <PdfPreview file={files[0].file} /> : <div className="empty-result"><div><FileText size={26} /></div><strong>Sin archivo seleccionado</strong><p>Elige una herramienta y añade un archivo para comenzar.</p></div>}</section></div>
  </div>
}
