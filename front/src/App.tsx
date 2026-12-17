import { FormEvent, useEffect, useState } from 'react'
import { NavLink, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import { Activity, ArrowRight, BarChart3, BookOpen, CalendarClock, CheckCircle2, ChevronLeft, ChevronRight, CircleHelp, CircleUserRound, ClipboardCheck, FileSearch, Files, LayoutDashboard, LogOut, Menu, Moon, Search, ShieldCheck, Sparkles, Sun, X } from 'lucide-react'
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { request } from './services/api'
import PdfToolsPage from './pages/PdfToolsPage'
import { HOSTED_DEMO, PAGES_DEMO } from './pages-mode'

type Json = Record<string, unknown>
type Dashboard = { demo: boolean; counts: Record<string, number>; compliance: number; by_type: { name: string; value: number }[]; by_status: { name: string; value: number }[]; activity: string[] }
const PAGES_DASHBOARD: Dashboard = { demo: true, counts: { total: 128, pending: 24, in_progress: 38, resolved: 66, due_soon: 8, overdue: 2 }, compliance: 82, by_type: [{ name: 'Información', value: 38 }, { name: 'Queja', value: 25 }, { name: 'Consulta', value: 32 }, { name: 'Otras', value: 33 }], by_status: [{ name: 'Pendientes', value: 24 }, { name: 'En trámite', value: 38 }, { name: 'Resueltas', value: 66 }], activity: ['Datos de muestra para explorar la interfaz', 'Sin conexión a un backend'] }
const NAV = [
  { to: '/', label: 'Panel general', icon: LayoutDashboard },
  { to: '/classify', label: 'Clasificación', agent: '01', icon: FileSearch },
  { to: '/deadlines', label: 'Vencimientos', agent: '02', icon: CalendarClock },
  { to: '/quality', label: 'Calidad', agent: '03', icon: ClipboardCheck },
  { to: '/analytics', label: 'Análisis', agent: '04', icon: BarChart3 },
  { to: '/knowledge', label: 'Conocimiento', agent: '05', icon: BookOpen },
  { to: '/pdf-tools', label: 'Herramientas PDF', icon: Files },
]
const COLLEAGUES = [
  { to: '/camilo', name: 'Camilo Pinzón' },
  { to: '/vayolet', name: 'Vayolet Rodríguez' },
  { to: '/andres', name: 'Andrés Villamil' },
]
const TYPES = [
  ['NNA', 'Niños, niñas y adolescentes'], ['GENERAL', 'Interés general'], ['PARTICULAR', 'Interés particular'],
  ['QUEJA', 'Queja'], ['RECLAMO', 'Reclamo'], ['SUGERENCIA', 'Sugerencia'], ['DENUNCIA', 'Denuncia'],
  ['FELICITACION', 'Felicitación'], ['INFORMACION', 'Acceso a información'], ['COPIA', 'Solicitud de copia'],
  ['CONSULTA', 'Consulta'], ['TRASLADO', 'Traslado por no competencia'],
]
const COLORS = ['#38bdf8', '#6366f1', '#34d399', '#fbbf24', '#fb7185']

function SigmaMark() { return <div className="sigma-mark">S<span className="mark-dot" /></div> }

function Login({ onLogin }: { onLogin: (name: string) => void }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try {
      const result = await request<{ access_token: string; name: string }>('/auth/login', 'POST', { username, password })
      sessionStorage.setItem('sigma_token', result.access_token)
      sessionStorage.setItem('sigma_name', result.name)
      onLogin(result.name)
    } catch (cause) { setError((cause as Error).message) } finally { setBusy(false) }
  }
  return <main className="login-screen"><div className="login-glow one" /><div className="login-glow two" />
    <div className="login-wrap"><section className="login-intro"><div className="brand"><SigmaMark /><div><strong>SIAC <em>IA</em></strong><small>Sistema inteligente de gestión</small></div></div>
      <div className="intro-copy"><span className="eyebrow"><span className="live-dot" /> {HOSTED_DEMO ? 'DEMOSTRACIÓN EN LÍNEA' : 'PLATAFORMA LOCAL · VERSIÓN 1.0'}</span><h1>Inteligencia que<br /><span>transforma procesos.</span></h1><p>Un espacio para organizar peticiones, anticipar vencimientos y convertir información en decisiones mejor fundamentadas.</p></div>
      <div className="intro-footer"><ShieldCheck size={18} /> Entorno privado de demostración <span>·</span> Sin conexión a sistemas institucionales</div>
    </section><section className="login-card"><div className="login-icon"><Sparkles size={25} /></div><p className="overline">BIENVENIDO A SIAC IA</p><h2>Inicia sesión</h2><p className="muted">Ingresa con tu cédula y contraseña para continuar.</p>
      <form onSubmit={submit}><label htmlFor="cedula">Número de cédula</label><input id="cedula" autoComplete="username" inputMode="numeric" value={username} onChange={e => setUsername(e.target.value)} placeholder="Tu número de cédula" required />
        <label htmlFor="clave">Contraseña</label><input id="clave" type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} placeholder="Tu contraseña" required />
        {error && <div className="error-banner" role="alert">{error}</div>}<button className="primary-button full" disabled={busy}>{busy ? 'Verificando…' : 'Ingresar a la plataforma'} <ArrowRight size={18} /></button></form>
      <div className="login-note"><CircleHelp size={16} /> {HOSTED_DEMO ? 'Solicita una cuenta de prueba al administrador.' : 'Acceso de prueba configurado solo en este equipo.'}</div></section></div>
    <div className="login-bottom">SIAC IA v1.0 <span>•</span> Plataforma independiente, no oficial</div></main>
}

function Shell({ name, onLogout, children }: { name: string; onLogout: () => void; children: React.ReactNode }) {
  const [collapsed, setCollapsed] = useState(false)
  const [agentsOpen, setAgentsOpen] = useState(true)
  const [mobile, setMobile] = useState(false)
  const [light, setLight] = useState(localStorage.getItem('sigma_theme') === 'light')
  useEffect(() => { document.documentElement.dataset.theme = light ? 'light' : 'dark'; localStorage.setItem('sigma_theme', light ? 'light' : 'dark') }, [light])
  return <div className={`app-shell ${collapsed ? 'collapsed' : ''}`}><aside className={`sidebar ${mobile ? 'mobile-open' : ''}`}><div className="side-brand"><SigmaMark /><div className="brand-words"><strong>SIAC <em>IA</em></strong><small>PLATAFORMA</small></div><button className="icon-button close-mobile" onClick={() => setMobile(false)} aria-label="Cerrar menú"><X size={19} /></button></div>
    <div className="side-group-label">ESPACIO DE TRABAJO</div><nav>{NAV.filter(item => !item.agent && item.to === '/').map(item => <NavLink key={item.to} to={item.to} end onClick={() => setMobile(false)} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}><item.icon size={19} /><span>{item.label}</span><i /></NavLink>)}<button type="button" className="nav-link agent-group-button" onClick={() => setAgentsOpen(!agentsOpen)} aria-expanded={agentsOpen}><CircleUserRound size={19} /><span>Alexander Sabogal</span><ChevronRight size={16} className={agentsOpen ? 'group-open' : ''} /></button>{agentsOpen && NAV.filter(item => item.agent).map(item => <NavLink key={item.to} to={item.to} onClick={() => setMobile(false)} className={({ isActive }) => `nav-link agent-nav agent-child ${isActive ? 'active' : ''}`}><item.icon size={19} /><span className="nav-copy"><small>AGENTE {item.agent}</small><strong>{item.label}</strong></span></NavLink>)}{NAV.filter(item => item.to === '/pdf-tools').map(item => <NavLink key={item.to} to={item.to} onClick={() => setMobile(false)} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}><item.icon size={19} /><span>{item.label}</span></NavLink>)}</nav>
    <nav className="colleague-nav" aria-label="Espacios de compañeros">{COLLEAGUES.map(person => <NavLink key={person.to} to={person.to} onClick={() => setMobile(false)} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}><CircleUserRound size={19} /><span>{person.name}</span></NavLink>)}</nav>
    <div className="side-bottom"><button className="collapse-button" onClick={() => setCollapsed(!collapsed)}>{collapsed ? <ChevronRight size={18} /> : <ChevronLeft size={18} />}<span>Contraer menú</span></button></div></aside>
    {mobile && <div className="mobile-scrim" onClick={() => setMobile(false)} />}
    <div className="main-area"><header className="topbar"><div className="top-left"><button className="icon-button mobile-menu" onClick={() => setMobile(true)} aria-label="Abrir menú"><Menu size={21} /></button><span className="top-section">SIAC IA <span>/</span> Espacio de trabajo</span></div><div className="top-actions"><span className="top-status"><span className="live-dot" /> {PAGES_DEMO ? 'Demo pública' : HOSTED_DEMO ? 'Demo en línea' : 'Sistema local'}</span><button className="icon-button" onClick={() => setLight(!light)} aria-label={light ? 'Activar modo oscuro' : 'Activar modo claro'}>{light ? <Moon size={19} /> : <Sun size={19} />}</button><div className="avatar" title={name}>{PAGES_DEMO ? 'DE' : name.split(' ').map(part => part[0]).slice(0, 2).join('').toUpperCase()}</div>{!PAGES_DEMO && <button className="icon-button" onClick={onLogout} title="Cerrar sesión" aria-label="Cerrar sesión"><LogOut size={19} /></button>}</div></header><div className="content">{children}</div></div></div>
}

function PageHeading({ eyebrow, title, description, icon: Icon }: { eyebrow: string; title: string; description: string; icon: typeof Activity }) {
  return <div className="page-heading"><div><div className="eyebrow"><Icon size={15} /> {eyebrow}</div><h1>{title}</h1><p>{description}</p></div><span className="demo-pill"><span className="live-dot" /> Datos de demostración</span></div>
}

function ColleaguePage({ name }: { name: string }) {
  return <><PageHeading eyebrow="ESPACIO DE TRABAJO" title={name} description="Las herramientas de este perfil se configurarán cuando definamos sus procesos." icon={CircleUserRound} /><section className="panel"><h3>Espacio de {name}</h3><p>Este módulo ya está creado. Sus tareas y permisos se añadirán después.</p></section></>
}

function DashboardPage({ name }: { name: string }) {
  const [data, setData] = useState<Dashboard | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { if (PAGES_DEMO) { setData(PAGES_DASHBOARD); return } request<Dashboard>('/dashboard').then(setData).catch(e => setError(e.message)) }, [])
  const cards = [
    ['Total de peticiones', 'total', 'neutral'], ['Pendientes', 'pending', 'amber'], ['En trámite', 'in_progress', 'blue'],
    ['Resueltas', 'resolved', 'green'], ['Próximas a vencer', 'due_soon', 'amber'], ['Vencidas', 'overdue', 'red'],
  ] as const
  return <><PageHeading eyebrow="VISTA GENERAL" title="Panel de control" description="Una visión clara del trabajo y los agentes en un solo lugar." icon={LayoutDashboard} />
    <div className="welcome-banner"><div><span>ESPACIO DE TRABAJO · SIAC IA</span><h2>{PAGES_DEMO ? 'Bienvenido a la demostración 👋' : `Bienvenido, ${name.split(' ')[0] || 'usuario'} 👋`}</h2><p>{PAGES_DEMO ? 'Explora el diseño con datos ficticios. Las operaciones requieren el servidor de SIAC IA.' : 'Tu centro de operaciones está listo. Explora los agentes y prueba los flujos con datos ficticios.'}</p></div><div className="banner-sigma">S</div></div>
    {error && <div className="error-banner">{error}. Comprueba que el backend esté iniciado.</div>}
    {data ? <><div className="metrics-grid">{cards.map(([label, key, tone]) => <div className="metric-card" key={key}><div className={`metric-symbol ${tone}`}><Activity size={19} /></div><span>{label}</span><strong>{data.counts[key]}</strong><small>Registro de ejemplo</small></div>)}</div>
      <div className="charts-grid"><section className="panel chart-panel"><div className="panel-head"><div><h3>Peticiones por tipología</h3><p>Distribución de registros simulados</p></div><BarChart3 size={20} /></div><div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><AreaChart data={data.by_type}><defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#38bdf8" stopOpacity={0.35}/><stop offset="100%" stopColor="#38bdf8" stopOpacity={0}/></linearGradient></defs><CartesianGrid stroke="var(--grid)" strokeDasharray="3 5" vertical={false}/><XAxis dataKey="name" tick={{ fill: 'var(--muted)', fontSize: 11 }} axisLine={false} tickLine={false}/><YAxis tick={{ fill: 'var(--muted)', fontSize: 11 }} axisLine={false} tickLine={false}/><Tooltip contentStyle={{ background: '#17243a', border: '1px solid #334155', borderRadius: 12, color: '#fff' }}/><Area type="monotone" dataKey="value" stroke="#38bdf8" strokeWidth={3} fill="url(#area)" /></AreaChart></ResponsiveContainer></div></section>
      <section className="panel chart-panel"><div className="panel-head"><div><h3>Estado de peticiones</h3><p>Seguimiento de la gestión</p></div><Activity size={20} /></div><div className="donut-row"><ResponsiveContainer width="58%" height={220}><PieChart><Pie data={data.by_status} dataKey="value" innerRadius={68} outerRadius={96} paddingAngle={4} stroke="none">{data.by_status.map((_, i) => <Cell key={i} fill={COLORS[i]} />)}</Pie><Tooltip contentStyle={{ background: '#17243a', border: '1px solid #334155', borderRadius: 12, color: '#fff' }}/></PieChart></ResponsiveContainer><div className="legend">{data.by_status.map((item, i) => <div key={item.name}><i style={{ background: COLORS[i] }} /> <span>{item.name}</span><b>{item.value}</b></div>)}</div></div></section></div>
      <div className="lower-grid single-panel"><section className="panel"><div className="panel-head"><div><h3>Resumen operativo</h3><p>Indicadores de muestra</p></div><CheckCircle2 size={20} /></div><div className="compliance"><span>Cumplimiento estimado</span><strong>{data.compliance}%</strong><div className="progress"><i style={{ width: `${data.compliance}%` }} /></div></div><h4>Actividad reciente</h4><div className="activity-list">{data.activity.map((line, i) => <div key={line}><span className={`activity-dot dot-${i}`} /><p>{line}<small>Ejemplo · sin datos reales</small></p></div>)}</div></section></div></> : !error && <div className="loading">Cargando panel…</div>}
  </>
}

function AgentForm({ title, subtitle, children, onSubmit, busy, result, error }: { title: string; subtitle: string; children: React.ReactNode; onSubmit: (e: FormEvent) => void; busy: boolean; result: Json | null; error: string }) {
  return <div className="agent-grid"><section className="panel form-panel"><div className="panel-head"><div><h3>{title}</h3><p>{subtitle}</p></div></div><form onSubmit={onSubmit}>{children}{PAGES_DEMO && <div className="info-banner">Esta vista es una muestra pública. Ejecutar el agente requiere el backend privado.</div>}<button className="primary-button" disabled={busy || PAGES_DEMO}>{busy ? 'Procesando…' : 'Ejecutar análisis'} <ArrowRight size={17} /></button></form></section><section className="panel result-panel"><div className="panel-head"><div><h3>Resultado</h3><p>La salida se muestra aquí</p></div><Sparkles size={19} /></div>{error && <div className="error-banner">{error}</div>}{result ? <Result data={result} /> : <div className="empty-result"><div><Sparkles size={26} /></div><strong>{PAGES_DEMO ? 'Requiere servidor' : 'Listo para comenzar'}</strong><p>{PAGES_DEMO ? 'Los resultados se generan en la versión completa con backend.' : 'Completa los campos y ejecuta el agente para ver el resultado.'}</p></div>}</section></div>
}

function Result({ data }: { data: Json }) {
  const hidden = new Set(['demo', 'orientative', 'sent'])
  const labels: Record<string, string> = { type: 'Código de tipología', label: 'Tipología', subject: 'Asunto', summary: 'Resumen', priority: 'Prioridad', suggested_area: 'Dependencia', days: 'Plazo en días hábiles', reason: 'Justificación', source: 'Referencia', human_validation_required: 'Validación humana', received: 'Fecha de recepción', due: 'Fecha de vencimiento', remaining_business_days: 'Días hábiles restantes', status: 'Estado', rules_version: 'Versión de reglas', holidays_configured: 'Festivos configurados', notice: 'Aviso', criteria: 'Criterios', suggestions: 'Sugerencias', total: 'Total de registros', missing: 'Datos faltantes', duplicates: 'Duplicados', by_status: 'Por estado', preview: 'Vista previa', answer: 'Respuesta', reference: 'Referencia documental', kind: 'Tipo de respuesta', source_file: 'Documento' }
  return <div className="result-list">{data.demo === true && <span className="result-tag">RESPUESTA SIMULADA</span>}{Object.entries(data).filter(([key]) => !hidden.has(key)).map(([key, value]) => <div className="result-item" key={key}><span>{labels[key] || key}</span><div>{typeof value === 'object' ? <pre>{JSON.stringify(value, null, 2)}</pre> : String(value)}</div></div>)}<p className="result-warning">Revisa y valida toda interpretación antes de usarla en un trámite.</p></div>
}

function useAgent(path: string) {
  const [busy, setBusy] = useState(false); const [result, setResult] = useState<Json | null>(null); const [error, setError] = useState('')
  async function run(body: unknown) { setBusy(true); setError(''); try { setResult(await request<Json>(`/agents/${path}`, 'POST', body)) } catch (cause) { setError((cause as Error).message) } finally { setBusy(false) } }
  return { busy, result, error, run }
}

function ClassifyPage() { const [text, setText] = useState(''); const a = useAgent('classify'); return <><PageHeading eyebrow="AGENTE 01 / CLASIFICACIÓN" title="Clasificación de peticiones" description="Obtén una sugerencia inicial de tipología y plazo. Confirma siempre el resultado." icon={FileSearch} /><AgentForm title="Nueva clasificación" subtitle="Escribe una petición ficticia para probar el flujo." onSubmit={e => { e.preventDefault(); void a.run({ text }) }} {...a}><label htmlFor="petition">Texto de la petición</label><textarea id="petition" minLength={15} maxLength={10000} rows={9} value={text} onChange={e => setText(e.target.value)} placeholder="Ejemplo: Solicito información sobre los servicios disponibles…" required/><small className="field-help">No ingreses información personal real.</small></AgentForm></> }

function DeadlinesPage() { const [type, setType] = useState('GENERAL'); const [received, setReceived] = useState(new Date().toISOString().slice(0, 10)); const [holidays, setHolidays] = useState(''); const a = useAgent('deadlines'); return <><PageHeading eyebrow="AGENTE 02 / VENCIMIENTOS" title="Control de vencimientos" description="Calcula fechas mediante reglas verificables y festivos que tú configuras." icon={CalendarClock} /><AgentForm title="Calcular plazo" subtitle="Reglas PCD-ATC-003 v2 · 18 de junio de 2025" onSubmit={e => { e.preventDefault(); void a.run({ type, received, holidays: holidays.split(/[\s,;]+/).filter(Boolean) }) }} {...a}><label htmlFor="type">Tipología</label><select id="type" value={type} onChange={e => setType(e.target.value)}>{TYPES.map(([code, label]) => <option value={code} key={code}>{label}</option>)}</select><label htmlFor="received">Fecha de recepción</label><input id="received" type="date" value={received} onChange={e => setReceived(e.target.value)} required/><label htmlFor="holidays">Festivos aplicables</label><textarea id="holidays" rows={3} value={holidays} onChange={e => setHolidays(e.target.value)} placeholder="AAAA-MM-DD, AAAA-MM-DD"/><small className="field-help">Separa las fechas con comas. Verifica el calendario de festivos antes de usar el cálculo.</small><div className="info-banner">Aclaración y ampliación: regla pendiente de validación institucional.</div></AgentForm></> }

function QualityPage() { const [petition, setPetition] = useState(''); const [response, setResponse] = useState(''); const a = useAgent('quality'); return <><PageHeading eyebrow="AGENTE 03 / CALIDAD" title="Calidad de respuestas" description="Una guía de revisión de cinco criterios. La evaluación final corresponde a una persona." icon={ClipboardCheck} /><AgentForm title="Revisar borrador" subtitle="Usa exclusivamente contenido de ejemplo." onSubmit={e => { e.preventDefault(); void a.run({ petition, response }) }} {...a}><label htmlFor="original">Petición original</label><textarea id="original" rows={5} minLength={10} value={petition} onChange={e => setPetition(e.target.value)} placeholder="Describe una petición ficticia…" required/><label htmlFor="response">Borrador de respuesta</label><textarea id="response" rows={5} minLength={10} value={response} onChange={e => setResponse(e.target.value)} placeholder="Escribe una respuesta de prueba…" required/></AgentForm></> }

const sampleRows = [{ id: 'DEMO-001', estado: 'Pendiente', tipologia: 'Información' }, { id: 'DEMO-002', estado: 'En trámite', tipologia: 'Queja' }, { id: 'DEMO-003', estado: 'Resuelta', tipologia: 'Consulta' }, { id: 'DEMO-003', estado: 'Resuelta', tipologia: 'Consulta' }]
function AnalyticsPage() { const [raw, setRaw] = useState(JSON.stringify(sampleRows, null, 2)); const a = useAgent('analytics'); function submit(e: FormEvent) { e.preventDefault(); try { const rows: unknown = JSON.parse(raw); if (!Array.isArray(rows)) throw new Error('Ingresa una lista JSON de registros.'); void a.run({ rows }) } catch (cause) { alert((cause as Error).message) } } return <><PageHeading eyebrow="AGENTE 04 / ANÁLISIS" title="Análisis administrativo" description="Explora indicadores, duplicados y datos faltantes con registros sintéticos." icon={BarChart3} /><AgentForm title="Datos de prueba" subtitle="Edita la lista JSON de ejemplo para explorar resultados." onSubmit={submit} {...a}><label htmlFor="data">Registros ficticios (JSON)</label><textarea id="data" className="code-input" rows={13} value={raw} onChange={e => setRaw(e.target.value)} required/><small className="field-help">La carga de Excel y CSV se incorporará en una fase posterior.</small></AgentForm></> }

function KnowledgePage() { const [question, setQuestion] = useState(''); const a = useAgent('knowledge'); return <><PageHeading eyebrow="AGENTE 05 / CONOCIMIENTO" title="Biblioteca de conocimiento" description="Consulta fragmentos verificados del procedimiento público y revisa sus referencias." icon={BookOpen} /><AgentForm title="Consulta documental" subtitle="Base inicial: PCD-ATC-003 v2." onSubmit={e => { e.preventDefault(); void a.run({ question }) }} {...a}><label htmlFor="question">Tu pregunta</label><textarea id="question" rows={6} minLength={5} value={question} onChange={e => setQuestion(e.target.value)} placeholder="Ejemplo: ¿Cuáles son los plazos para responder peticiones?" required/><div className="info-banner">Esta primera versión responde solo sobre plazos y criterios de calidad documentados. No usa un modelo externo.</div></AgentForm></> }

export default function App() {
  const [name, setName] = useState(PAGES_DEMO ? 'Visitante' : sessionStorage.getItem('sigma_token') ? sessionStorage.getItem('sigma_name') || 'Usuario' : '')
  const [message, setMessage] = useState('')
  const navigate = useNavigate()
  function onLogin(value: string) { setName(value); setMessage(`${value} ingresó`); navigate('/'); setTimeout(() => setMessage(''), 5000) }
  function logout() { sessionStorage.removeItem('sigma_token'); sessionStorage.removeItem('sigma_name'); setName(''); navigate('/') }
  if (!name) return <Login onLogin={onLogin} />
  return <Shell name={name} onLogout={logout}>{PAGES_DEMO && <div className="info-banner" role="status">Demostración pública con datos ficticios. El login, los agentes y el procesamiento PDF requieren el servidor de SIAC IA.</div>}{message && <div className="toast" role="status"><CheckCircle2 size={18} /> {message}<button onClick={() => setMessage('')} aria-label="Cerrar mensaje"><X size={16}/></button></div>}<Routes><Route path="/" element={<DashboardPage name={name}/>}/><Route path="/classify" element={<ClassifyPage/>}/><Route path="/deadlines" element={<DeadlinesPage/>}/><Route path="/quality" element={<QualityPage/>}/><Route path="/analytics" element={<AnalyticsPage/>}/><Route path="/knowledge" element={<KnowledgePage/>}/><Route path="/pdf-tools" element={<PdfToolsPage/>}/>{COLLEAGUES.map(person => <Route key={person.to} path={person.to} element={<ColleaguePage name={person.name}/>} />)}<Route path="*" element={<Navigate to="/" replace/>}/></Routes></Shell>
}
