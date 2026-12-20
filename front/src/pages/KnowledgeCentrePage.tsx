import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { BookOpen, CheckCircle2, ChevronLeft, ChevronRight, CircleAlert, FileText, GraduationCap, Library, Search, ShieldCheck, Star, Upload, X } from 'lucide-react'
import { API, request } from '../services/api'
import { PAGES_DEMO } from '../pages-mode'
import DependencyExplorer, { type Learning } from './DependencyExplorer'
import './knowledge-centre.css'

type Kind = 'dependency' | 'entity' | 'rule'
type Tab = 'overview' | Kind | 'simulator' | 'academy' | 'library'
type Item = { id: number; kind: Kind; page: number; title: string; content: string; confusion: string; exclusion: string; status: string; document: string; version_id: number; favorite: boolean }
type Counts = { dependencies: number; entities: number; rules: number; pending: number; no_vigente: number; favorites: number }
type Summary = { counts: Counts; admin: boolean; source_access?: boolean }
type Document = { slug: string; filename: string; version_id: number; page_count: number; record_count: number; imported_at: string; is_current: boolean }
type Question = { id: string; question: string; options: string[]; source: string }
type Academy = { questions: Question[]; attempts: { question_id: string; correct: boolean; answered_at: string }[] }
type Guidance = { alternatives: { name: string; reason: string; source: string }[]; questions: string[]; human_validation_required: boolean; action_executed: boolean }
type Guided = Guidance & { summary: string; need: string; document_matches: { title: string; page: number; document: string; reason: string; confusion: string; exclusion: string; status: string }[] }

const tabs: { id: Tab; label: string }[] = [
  { id: 'overview', label: 'Inicio' }, { id: 'dependency', label: 'Dependencias' }, { id: 'entity', label: 'Entidades' },
  { id: 'rule', label: 'Tips y reglas' }, { id: 'simulator', label: 'Simulador' }, { id: 'academy', label: 'Academia' }, { id: 'library', label: 'Biblioteca' },
]
const statusLabels: Record<string, string> = { pendiente: 'Pendiente de validación', validado: 'Validado por usuario', requiere_actualizacion: 'Requiere actualización', no_vigente: 'No vigente según la fuente' }
const kinds: Record<Kind, string> = { dependency: 'Dependencia interna', entity: 'Entidad externa', rule: 'Tip operativo' }
function normalize(value: string) { return value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase() }

async function authorizedFile(path: string, method: 'GET' | 'POST', body?: FormData): Promise<Blob | Record<string, unknown>> {
  const token = sessionStorage.getItem('sigma_token')
  const response = await fetch(`${API}${path}`, { method, headers: token ? { Authorization: `Bearer ${token}` } : {}, body })
  if (!response.ok) {
    const error = await response.json().catch(() => ({})) as { detail?: string }
    throw new Error(error.detail || `Error del servidor (${response.status})`)
  }
  return method === 'GET' ? response.blob() : response.json()
}

export default function KnowledgeCentrePage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const requestedTab = searchParams.get('section')
  const tab: Tab = tabs.find(option => option.id === requestedTab)?.id || 'overview'
  function setTab(next: Tab) { setSearchParams({ section: next }) }
  const [summary, setSummary] = useState<Summary | null>(null)
  const [items, setItems] = useState<Item[]>([])
  const [documents, setDocuments] = useState<Document[]>([])
  const [academy, setAcademy] = useState<Academy | null>(null)
  const [learning, setLearning] = useState<Learning[]>([])
  const [cardId, setCardId] = useState<number | null>(null)
  const [cardRevealed, setCardRevealed] = useState(false)
  const [query, setQuery] = useState('')
  const [matches, setMatches] = useState<Item[] | null>(null)
  const [sort, setSort] = useState<'name' | 'source'>('name')
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<Item | null>(null)
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState<Item | null>(null)
  const [sourceUrl, setSourceUrl] = useState('')
  const sourceRef = useRef('')
  const [caseText, setCaseText] = useState('')
  const [address, setAddress] = useState('unknown')
  const [guidance, setGuidance] = useState<Guided | null>(null)
  const [selectedAnswers, setSelectedAnswers] = useState<Record<string, number>>({})
  const [answerResults, setAnswerResults] = useState<Record<string, { correct: boolean; answer: number; source: string; explanation: string }>>({})
  const [loading, setLoading] = useState(!PAGES_DEMO)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  async function refresh() {
    const [nextSummary, nextItems, nextDocuments, nextAcademy, nextLearning] = await Promise.all([
      request<Summary>('/agent05/dashboard'), request<Item[]>('/agent05/records'),
      request<Document[]>('/agent05/documents'), request<Academy>('/agent05/academy'), request<Learning[]>('/agent05/learning'),
    ])
    setSummary(nextSummary); setItems(nextItems); setDocuments(nextDocuments); setAcademy(nextAcademy); setLearning(nextLearning)
  }
  useEffect(() => { if (PAGES_DEMO) return; refresh().catch(cause => setError((cause as Error).message)).finally(() => setLoading(false)) }, [])
  useEffect(() => {
    if (!query.trim() || PAGES_DEMO) { setMatches(null); return }
    const timer = window.setTimeout(() => request<Item[]>(`/agent05/search?q=${encodeURIComponent(query.trim())}`).then(setMatches).catch(cause => setError((cause as Error).message)), 250)
    return () => window.clearTimeout(timer)
  }, [query])
  useEffect(() => { setPage(1) }, [tab, query, sort])
  useEffect(() => () => { if (sourceRef.current) URL.revokeObjectURL(sourceRef.current) }, [])

  const shown = useMemo(() => {
    const from = matches ?? items
    const filtered = from.filter(item => tab === 'overview' || tab === 'library' || tab === 'academy' || tab === 'simulator' || item.kind === tab)
    return [...filtered].sort((a, b) => sort === 'name' ? a.title.localeCompare(b.title, 'es') : a.document.localeCompare(b.document) || a.page - b.page)
  }, [items, matches, tab, sort])
  const pages = Math.max(1, Math.ceil(shown.length / 8))
  const pageItems = shown.slice((page - 1) * 8, page * 8)
  const latest = documents.filter(document => document.is_current)
  const correctIds = new Set(academy?.attempts.filter(attempt => attempt.correct).map(attempt => attempt.question_id) || [])
  const dependencyCards = items.filter(item => item.kind === 'dependency')
  const dueCards = dependencyCards.filter(item => { const record = learning.find(row => row.record_id === item.id); return !record || record.level === 'repasar' || new Date(record.next_review_at) <= new Date() })
  const activeCard = dependencyCards.find(item => item.id === cardId) || dueCards[0]
  const displayError = error

  function openItem(item: Item) { setSelected(item); setDraft({ ...item }); setEditing(false); setError('') }
  function closeSource() { if (sourceRef.current) URL.revokeObjectURL(sourceRef.current); sourceRef.current = ''; setSourceUrl('') }
  async function openSource(item: Item) {
    setBusy(true); setError('')
    try {
      const blob = await authorizedFile(`/agent05/documents/${item.document}/versions/${item.version_id}/file`, 'GET') as Blob
      closeSource()
      const url = URL.createObjectURL(blob)
      sourceRef.current = url
      setSourceUrl(`${url}#page=${item.page}`)
    } catch (cause) { setError((cause as Error).message) } finally { setBusy(false) }
  }
  async function importFiles(files: FileList | null) {
    if (!files?.length) return
    setBusy(true); setError(''); setNotice('')
    try {
      for (const file of Array.from(files)) {
        const body = new FormData(); body.append('file', file)
        await authorizedFile('/agent05/documents/import', 'POST', body)
      }
      await refresh()
      setNotice('Documentos importados. Los registros quedan pendientes de validación.')
    } catch (cause) { setError((cause as Error).message) } finally { setBusy(false) }
  }
  async function favorite(item: Item) {
    try {
      const result = await request<{ favorite: boolean }>(`/agent05/knowledge/${item.id}/favorite`, 'POST')
      setItems(current => current.map(row => row.id === item.id ? { ...row, favorite: result.favorite } : row))
      setSelected(current => current?.id === item.id ? { ...current, favorite: result.favorite } : current)
      setSummary(current => current ? { ...current, counts: { ...current.counts, favorites: current.counts.favorites + (result.favorite ? 1 : -1) } } : current)
    } catch (cause) { setError((cause as Error).message) }
  }
  async function save() {
    if (!draft) return
    setBusy(true); setError('')
    try {
      await request(`/agent05/knowledge/${draft.id}`, 'PATCH', { title: draft.title, content: draft.content, confusion: draft.confusion, exclusion: draft.exclusion, status: draft.status })
      await refresh(); setSelected(draft); setEditing(false); setNotice('Cambio guardado con historial de auditoría.')
    } catch (cause) { setError((cause as Error).message) } finally { setBusy(false) }
  }
  async function runCase() {
    setBusy(true); setError('')
    try { setGuidance(await request<Guided>('/agent05/guide', 'POST', { text: caseText, exact_address: address === 'unknown' ? null : address === 'yes' })) }
    catch (cause) { setError((cause as Error).message) } finally { setBusy(false) }
  }
  async function reviewCard(item: Item, remembered: boolean) {
    setBusy(true); setError('')
    try {
      await request(`/agent05/learning/${item.id}`, 'POST', { remembered })
      setLearning(await request<Learning[]>('/agent05/learning'))
      setCardId(dueCards.find(other => other.id !== item.id)?.id ?? null)
      setCardRevealed(false)
    } catch (cause) { setError((cause as Error).message) } finally { setBusy(false) }
  }
  async function submitAnswer(question: Question) {
    const selected = selectedAnswers[question.id]
    if (selected === undefined) return
    setBusy(true); setError('')
    try {
      const result = await request<{ correct: boolean; answer: number; source: string; explanation: string }>('/agent05/academy/answers', 'POST', { question_id: question.id, selected })
      setAnswerResults(current => ({ ...current, [question.id]: result }))
      setAcademy(await request<Academy>('/agent05/academy'))
    } catch (cause) { setError((cause as Error).message) } finally { setBusy(false) }
  }

  return <div className="knowledge-page">
    <div className="page-heading"><div><div className="eyebrow"><BookOpen size={15} /> AGENTE 05 · SIAC IA</div><h1>Dependencias y Entidades · Centro de Conocimiento</h1><p>Consulta fuentes, explora competencias y practica con casos ficticios. Toda orientación requiere revisión humana.</p></div><span className="knowledge-badge"><ShieldCheck size={15} /> Fuentes trazables</span></div>
    {PAGES_DEMO && <div className="info-banner" role="status">El Agente 05 requiere el servidor de SIAC IA. Esta vista de GitHub Pages no procesa documentos.</div>}
    {error && <div className="error-banner" role="alert">{displayError}</div>}
    {notice && <div className="pdf-success" role="status">{notice}</div>}
    {loading && <div className="loading">Cargando conocimiento…</div>}
    {!loading && !PAGES_DEMO && <>
      <div className="knowledge-search"><Search size={19} /><input aria-label="Buscar conocimiento" placeholder="Buscar dependencia, entidad, servicio, competencia o sinónimo…" value={query} onChange={event => setQuery(event.target.value)} maxLength={250} />{query && <button type="button" onClick={() => setQuery('')} aria-label="Limpiar búsqueda"><X size={16} /></button>}</div>
      <div className="knowledge-tabs" role="tablist" aria-label="Secciones del Agente 05">{tabs.map(option => <button key={option.id} role="tab" aria-selected={tab === option.id} className={tab === option.id ? 'active' : ''} onClick={() => setTab(option.id)}>{option.label}</button>)}</div>
      {tab === 'overview' && !summary && <section className="panel knowledge-list"><h3>Conexión pendiente</h3><p>Los indicadores aparecerán cuando el Agente 05 pueda consultar PostgreSQL.</p></section>}
      {tab === 'overview' && summary && <>
        <div className="knowledge-stats">{([['Dependencias', summary?.counts.dependencies], ['Entidades', summary?.counts.entities], ['Reglas', summary?.counts.rules], ['Pendientes', summary?.counts.pending], ['No vigentes', summary?.counts.no_vigente], ['Favoritos', summary?.counts.favorites]] as const).map(([label, count]) => <div className="panel" key={label}><span>{label}</span><strong>{count ?? 0}</strong></div>)}</div>
        <div className="knowledge-overview-grid"><section className="panel"><h3>Accesos rápidos</h3><p>Explora los datos extraídos de los tres documentos.</p><div className="knowledge-quick">{tabs.filter(option => ['dependency', 'entity', 'rule', 'simulator', 'academy', 'library'].includes(option.id)).map(option => <button key={option.id} onClick={() => setTab(option.id)}>{option.label}<ChevronRight size={16} /></button>)}</div></section><section className="panel"><h3>Progreso de aprendizaje</h3><p>{correctIds.size} de {academy?.questions.length || 0} preguntas respondidas correctamente.</p><div className="knowledge-progress"><span style={{ width: `${(correctIds.size / Math.max(academy?.questions.length || 1, 1)) * 100}%` }} /></div><button className="knowledge-link" onClick={() => setTab('academy')}>Abrir Academia SIAC <ChevronRight size={16} /></button><h3>Favoritos</h3>{items.filter(item => item.favorite).length ? items.filter(item => item.favorite).slice(0, 4).map(item => <button className="knowledge-link" key={item.id} onClick={() => openItem(item)}>{item.title}</button>) : <p>Aún no tienes favoritos.</p>}</section></div>
        {!items.length && <div className="info-banner">La biblioteca está vacía. {summary?.admin ? 'Abre Biblioteca e importa DEPENDENCIAS Y ENTIDADES.pdf, entidad.pdf y tips.pdf.' : 'Solicita al administrador que importe los documentos.'}</div>}
      </>}
      {tab === 'dependency' && <DependencyExplorer items={dependencyCards} progress={learning} onOpen={openItem} onFavorite={item => void favorite(item)} />}
      {((['entity', 'rule'] as Tab[]).includes(tab) || (tab === 'overview' && query.trim())) && <section className="panel knowledge-list"><div className="knowledge-list-head"><div><h3>{tab === 'entity' ? 'Entidades externas' : tab === 'rule' ? 'Tips operativos' : 'Resultados de búsqueda'}</h3><p>{shown.length} registros · ninguno se valida automáticamente</p></div><label>Ordenar <select value={sort} onChange={event => setSort(event.target.value as 'name' | 'source')}><option value="name">Nombre</option><option value="source">Fuente y página</option></select></label></div>{pageItems.length ? pageItems.map(item => <button key={item.id} className="knowledge-row" onClick={() => openItem(item)}><span className="knowledge-row-icon">{item.kind === 'rule' ? <CircleAlert size={19} /> : <BookOpen size={19} />}</span><span className="knowledge-row-main"><strong>{item.title}</strong><small>{item.content.slice(0, 180)}{item.content.length > 180 ? '…' : ''}</small></span><span className={`knowledge-status ${item.status}`}>{statusLabels[item.status] || item.status}</span><span className="knowledge-source">{item.document} · p. {item.page}</span><ChevronRight size={17} /></button>) : <div className="knowledge-empty">Sin resultados. Prueba otro término o importa el documento correspondiente.</div>}<div className="knowledge-pagination"><button disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Página anterior"><ChevronLeft size={17} /></button><span>Página {page} de {pages}</span><button disabled={page >= pages} onClick={() => setPage(page + 1)} aria-label="Página siguiente"><ChevronRight size={17} /></button></div></section>}
      {tab === 'simulator' && <section className="panel knowledge-simulator"><h3>Simulador de casos ficticios</h3><p>Escribe una situación inventada. El sistema muestra alternativas con fuente y dudas por resolver; no asigna ni cierra peticiones.</p><label>Descripción del caso<textarea rows={5} value={caseText} onChange={event => setCaseText(event.target.value)} placeholder="Ejemplo: Reportan un cambuche en una dirección exacta…" maxLength={2000} /></label><label>¿Se conoce dirección exacta?<select value={address} onChange={event => setAddress(event.target.value)}><option value="unknown">No se sabe</option><option value="yes">Sí</option><option value="no">No</option></select></label><button className="primary-button" disabled={busy || caseText.trim().length < 5} onClick={() => void runCase()}>Consultar orientación</button>{guidance && <div className="knowledge-guidance"><h3>Orientación para revisar</h3><p><strong>Resumen:</strong> {guidance.summary}</p><p><strong>Necesidad por confirmar:</strong> {guidance.need}</p>{guidance.document_matches.length > 0 && <><h4>Coincidencias documentales (no determinan competencia)</h4>{guidance.document_matches.map((match, index) => <div key={index}><strong>{match.title}</strong><p>{match.reason}</p>{match.confusion && <p>Posible confusión: {match.confusion}</p>}{match.exclusion && <p>Restricción: {match.exclusion}</p>}<small>{match.document} · p. {match.page} · {match.status}</small></div>)}</>}<h4>Alternativas de reglas documentadas</h4>{guidance.alternatives.map((option, index) => <div key={`${option.name}-${index}`}><strong>{option.name}</strong><p>{option.reason}</p><small>{option.source}</small></div>)}{guidance.questions.map((question, index) => <p className="knowledge-question" key={index}>{question}</p>)}<p className="knowledge-caution">Revisión humana obligatoria. No se ejecutó ninguna acción en Bogotá Te Escucha.</p></div>}</section>}
      {tab === 'academy' && <section className="panel knowledge-academy"><div className="knowledge-list-head"><div><h3>Academia SIAC</h3><p>Práctica con fuentes documentales y respuestas explicadas.</p></div><span>{correctIds.size}/{academy?.questions.length || 0} correctas</span></div><div className="knowledge-flashcards"><h4>Tarjetas de memoria · {learning.length} estudiadas · {dueCards.length} por repasar</h4>{activeCard ? <><p>{activeCard.title}</p>{cardRevealed ? <><div className="dependency-section green"><strong>Servicios documentados</strong><p>{activeCard.content}</p></div><small>{activeCard.document} · página {activeCard.page}</small><div className="knowledge-detail-actions"><button disabled={busy} onClick={() => void reviewCard(activeCard, false)}>Necesito repasar</button><button disabled={busy} onClick={() => void reviewCard(activeCard, true)}>Lo recordé</button></div></> : <button className="knowledge-link" onClick={() => setCardRevealed(true)}>Mostrar respuesta</button>}</> : <p>Las tarjetas volverán cuando llegue su próxima fecha de repaso.</p>}</div>{academy?.attempts.length ? <p>Historial real: {academy.attempts.length} respuestas registradas · {academy.attempts.filter(attempt => !attempt.correct).length} incorrectas para repasar.</p> : null}{academy?.questions.map(question => <div className="knowledge-quiz" key={question.id}><h4>{question.question}</h4><div role="radiogroup" aria-label={question.question}>{question.options.map((option, index) => <label key={option}><input type="radio" name={`question-${question.id}`} checked={selectedAnswers[question.id] === index} onChange={() => setSelectedAnswers(current => ({ ...current, [question.id]: index }))} />{option}</label>)}</div><button className="knowledge-link" disabled={busy || selectedAnswers[question.id] === undefined} onClick={() => void submitAnswer(question)}>Comprobar respuesta</button>{answerResults[question.id] && <p className={answerResults[question.id].correct ? 'knowledge-correct' : 'knowledge-incorrect'}>{answerResults[question.id].correct ? 'Correcto' : `Revisa: ${question.options[answerResults[question.id].answer]}`} · {answerResults[question.id].source}. {answerResults[question.id].explanation}</p>}</div>)}</section>}
      {tab === 'library' && <section className="panel knowledge-library"><div className="knowledge-list-head"><div><h3>Biblioteca documental</h3><p>Versiones, páginas de origen y documentos originales protegidos.</p></div><Library size={22} /></div>{summary?.admin && <label className="knowledge-upload"><Upload size={20} /><span>Importar DEPENDENCIAS Y ENTIDADES.pdf, matrix.pdf, entidad.pdf o tips.pdf</span><input type="file" accept=".pdf,application/pdf" multiple disabled={busy} onChange={event => { void importFiles(event.target.files); event.target.value = '' }} /></label>}{documents.length ? documents.map(document => <div className="knowledge-document" key={document.version_id}><FileText size={20} /><div><strong>{document.filename} {document.is_current ? '· versión actual' : '· versión anterior'}</strong><small>{document.page_count} páginas · {document.record_count} registros · {new Date(document.imported_at).toLocaleDateString('es-CO')}</small></div>{summary?.source_access && <button onClick={() => void openSource({ document: document.slug, version_id: document.version_id, page: 1 } as Item)}>Ver original</button>}</div>) : <div className="knowledge-empty">Todavía no se han importado documentos.</div>}{!summary?.source_access && <p className="knowledge-caution">Solo el administrador puede ver los PDF originales.</p>}</section>}
    </>}
    {selected && <div className="knowledge-overlay" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget) setSelected(null) }}><section className="knowledge-detail panel" role="dialog" aria-modal="true" aria-label={`Detalle de ${selected.title}`}><button className="knowledge-close" onClick={() => setSelected(null)} aria-label="Cerrar detalle"><X size={19} /></button><div className="eyebrow">{kinds[selected.kind]}</div><h2>{selected.title}</h2><span className={`knowledge-status ${selected.status}`}>{statusLabels[selected.status] || selected.status}</span><p className="knowledge-source">{selected.document} · página {selected.page} · versión {selected.version_id}</p>{editing && draft ? <div className="knowledge-edit"><label>Nombre<input value={draft.title} onChange={event => setDraft({ ...draft, title: event.target.value })} /></label><label>Servicios y competencias<textarea rows={8} value={draft.content} onChange={event => setDraft({ ...draft, content: event.target.value })} /></label><label>Confusiones<textarea rows={4} value={draft.confusion} onChange={event => setDraft({ ...draft, confusion: event.target.value })} /></label><label>Exclusiones<textarea rows={4} value={draft.exclusion} onChange={event => setDraft({ ...draft, exclusion: event.target.value })} /></label><label>Estado<select value={draft.status} onChange={event => setDraft({ ...draft, status: event.target.value })}>{Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label><button className="primary-button" disabled={busy} onClick={() => void save()}>Guardar con historial</button><button className="knowledge-link" onClick={() => setEditing(false)}>Cancelar</button></div> : <><div className="dependency-section green"><strong>Servicios que maneja</strong><p>{selected.content || "Información pendiente de validación"}</p></div><div className="dependency-section yellow"><strong>Lo confunden con</strong><p>{selected.confusion || "Información pendiente de validación"}</p></div><div className="dependency-section red"><strong>No es competencia</strong><p>{selected.exclusion || "Información pendiente de validación"}</p></div><div className="dependency-section blue"><strong>Tips y advertencias</strong><p>{selected.status === "no_vigente" ? "La fuente señala falta de vigencia; valida antes de utilizar esta dependencia." : "Consulta el contexto, las confusiones y la fuente original antes de asignar. No se ha validado automáticamente la vigencia."}</p></div></>}<div className="knowledge-detail-actions"><button onClick={() => void favorite(selected)}><Star size={16} fill={selected.favorite ? 'currentColor' : 'none'} /> {selected.favorite ? 'Quitar favorito' : 'Favorito'}</button>{summary?.source_access && <button onClick={() => void openSource(selected)} disabled={busy}><FileText size={16} /> Ver fuente original</button>}{summary?.admin && <button onClick={() => setEditing(true)}>Editar y validar</button>}</div><p className="knowledge-caution"><CheckCircle2 size={16} /> Fuente de referencia. Confirma vigencia y competencia antes de tomar decisiones.</p></section></div>}
    {sourceUrl && <div className="knowledge-overlay"><section className="knowledge-source-modal panel" role="dialog" aria-modal="true" aria-label="Fuente original"><div><strong>Documento original protegido</strong><button onClick={closeSource} aria-label="Cerrar documento"><X size={19} /></button></div><iframe src={sourceUrl} title="Página original del PDF" /></section></div>}
  </div>
}
