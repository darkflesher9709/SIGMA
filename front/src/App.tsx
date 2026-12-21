import { FormEvent, useEffect, useState } from 'react'
import { Link, NavLink, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { Activity, ArrowRight, BarChart3, BookOpen, Building2, CheckCircle2, ChevronLeft, ChevronRight, CircleHelp, CircleUserRound, Files, FlaskConical, GraduationCap, Home, Landmark, LayoutDashboard, LibraryBig, Lightbulb, LogOut, Menu, Moon, Search, ShieldCheck, Sparkles, Sun, X } from 'lucide-react'
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { request } from './services/api'
import PdfToolsPage from './pages/PdfToolsPage'
import KnowledgeCentrePage from './pages/KnowledgeCentrePage'
import EquipmentEvidencePage from './pages/EquipmentEvidencePage'
import { HOSTED_DEMO, PAGES_DEMO } from './pages-mode'

type Dashboard = { demo: boolean; counts: Record<string, number>; compliance: number; by_type: { name: string; value: number }[]; by_status: { name: string; value: number }[]; activity: string[] }
const PAGES_DASHBOARD: Dashboard = { demo: true, counts: { total: 128, pending: 24, in_progress: 38, resolved: 66, due_soon: 8, overdue: 2 }, compliance: 82, by_type: [{ name: 'Información', value: 38 }, { name: 'Queja', value: 25 }, { name: 'Consulta', value: 32 }, { name: 'Otras', value: 33 }], by_status: [{ name: 'Pendientes', value: 24 }, { name: 'En trámite', value: 38 }, { name: 'Resueltas', value: 66 }], activity: ['Datos de muestra para explorar la interfaz', 'Sin conexión a un backend'] }
const NAV = [
  { to: '/', label: 'Panel general', icon: LayoutDashboard },
  { to: '/knowledge', label: 'Conocimiento', agent: '05', icon: BookOpen },
  { to: '/pdf-tools', label: 'Herramientas PDF', icon: Files },
]
const KNOWLEDGE_SECTIONS = [
  { id: 'overview', label: 'Inicio', icon: Home },
  { id: 'dependency', label: 'Dependencias', icon: Building2 },
  { id: 'entity', label: 'Entidades', icon: Landmark },
  { id: 'rule', label: 'Tips y reglas', icon: Lightbulb },
  { id: 'simulator', label: 'Simulador', icon: FlaskConical },
  { id: 'academy', label: 'Academia', icon: GraduationCap },
  { id: 'library', label: 'Biblioteca', icon: LibraryBig },
] as const
const COLLEAGUES = [
  { to: '/camilo', name: 'Camilo Pinzón' },
  { to: '/vayolet', name: 'Vayolet Rodríguez' },
  { to: '/andres', name: 'Andrés Villamil' },
]
const COLORS = ['#1263dc', '#31a6ed', '#76c3f3', '#4b79bc', '#7f9dc9']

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

function Shell({ name, onLogout, evidenceAccess, children }: { name: string; onLogout: () => void; evidenceAccess: boolean; children: React.ReactNode }) {
  const [collapsed, setCollapsed] = useState(false)
  const [agentsOpen, setAgentsOpen] = useState(false)
  const [knowledgeOpen, setKnowledgeOpen] = useState(true)
  const [vayoletOpen, setVayoletOpen] = useState(false)
  const [vayoletKnowledgeOpen, setVayoletKnowledgeOpen] = useState(true)
  const [mobile, setMobile] = useState(false)
  const location = useLocation()
  const knowledgeSection = new URLSearchParams(location.search).get('section') || 'overview'
  const knowledgeLinks = (base: string) => KNOWLEDGE_SECTIONS.map(section => {
    const Icon = section.icon
    const active = location.pathname === base && knowledgeSection === section.id
    return <Link key={section.id} to={`${base}?section=${section.id}`} onClick={() => setMobile(false)} className={`knowledge-subnav-link ${active ? 'active' : ''}`} aria-current={active ? 'page' : undefined}><Icon size={17} /><span>{section.label}</span></Link>
  })
  const [light, setLight] = useState(localStorage.getItem('siac_theme_blue') !== 'dark')
  useEffect(() => { document.documentElement.dataset.theme = light ? 'light' : 'dark'; localStorage.setItem('siac_theme_blue', light ? 'light' : 'dark') }, [light])
  useEffect(() => { if (location.pathname === '/knowledge') setAgentsOpen(true) }, [location.pathname])
  useEffect(() => { if (location.pathname.startsWith('/vayolet')) setVayoletOpen(true) }, [location.pathname])
  return <div className={`app-shell ${collapsed ? 'collapsed' : ''}`}><aside className={`sidebar ${mobile ? 'mobile-open' : ''}`}><div className="side-brand"><SigmaMark /><div className="brand-words"><strong>SIAC <em>IA</em></strong><small>PLATAFORMA</small></div><button className="icon-button close-mobile" onClick={() => setMobile(false)} aria-label="Cerrar menú"><X size={19} /></button></div>
    <div className="side-group-label">ESPACIO DE TRABAJO</div><nav>{NAV.filter(item => !item.agent && item.to === '/').map(item => <NavLink key={item.to} to={item.to} end onClick={() => setMobile(false)} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}><item.icon size={19} /><span>{item.label}</span><i /></NavLink>)}{NAV.filter(item => item.to === '/pdf-tools').map(item => <NavLink key={item.to} to={item.to} onClick={() => setMobile(false)} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}><item.icon size={19} /><span>{item.label}</span></NavLink>)}</nav>
    <div className="side-group-label user-group-label">USUARIOS SIAC</div><nav className="colleague-nav" aria-label="Espacios de compañeros"><button type="button" className="nav-link agent-group-button" onClick={() => setAgentsOpen(!agentsOpen)} aria-expanded={agentsOpen}><CircleUserRound size={19} /><span>Alexander Sabogal</span><ChevronRight size={16} className={agentsOpen ? 'group-open' : ''} /></button>{agentsOpen && <div className="knowledge-nav-group"><button type="button" className={`nav-link agent-nav agent-child knowledge-toggle ${location.pathname === '/knowledge' ? 'active' : ''}`} onClick={() => { setCollapsed(false); setKnowledgeOpen(!knowledgeOpen) }} aria-expanded={knowledgeOpen} aria-controls="knowledge-subnav"><BookOpen size={19} /><span className="nav-copy"><small>AGENTE 05</small><strong>Conocimiento</strong></span><ChevronRight size={16} className={knowledgeOpen ? 'group-open' : ''} /></button>{knowledgeOpen && <div id="knowledge-subnav" className="knowledge-subnav" aria-label="Secciones de Conocimiento">{knowledgeLinks('/knowledge')}</div>}</div>}{COLLEAGUES.map(person => person.to === '/vayolet' ? <div key={person.to} className="colleague-knowledge-group"><button type="button" className={`nav-link agent-group-button ${location.pathname.startsWith('/vayolet') ? 'active' : ''}`} onClick={() => { setCollapsed(false); setVayoletOpen(!vayoletOpen) }} aria-expanded={vayoletOpen} aria-controls="vayolet-agents"><CircleUserRound size={19} /><span>{person.name}</span><ChevronRight size={16} className={vayoletOpen ? 'group-open' : ''} /></button>{vayoletOpen && <div id="vayolet-agents" className="knowledge-nav-group"><button type="button" className={`nav-link agent-nav agent-child knowledge-toggle ${location.pathname === '/vayolet/knowledge' ? 'active' : ''}`} onClick={() => setVayoletKnowledgeOpen(!vayoletKnowledgeOpen)} aria-expanded={vayoletKnowledgeOpen} aria-controls="knowledge-subnav-vayolet"><BookOpen size={19} /><span className="nav-copy"><small>AGENTE 05</small><strong>Conocimiento</strong></span><ChevronRight size={16} className={vayoletKnowledgeOpen ? 'group-open' : ''} /></button>{vayoletKnowledgeOpen && <div id="knowledge-subnav-vayolet" className="knowledge-subnav" aria-label="Conocimiento de Vayolet">{knowledgeLinks('/vayolet/knowledge')}</div>}</div>}</div> : <NavLink key={person.to} to={person.to} onClick={() => setMobile(false)} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}><CircleUserRound size={19} /><span>{person.name}</span></NavLink>)}{evidenceAccess && <NavLink to="/victoria/equipos" onClick={() => setMobile(false)} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}><CircleUserRound size={19} /><span>Victoria · Entrega de equipos</span></NavLink>}</nav>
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

function DashboardPage({ name, evidenceAccess }: { name: string; evidenceAccess: boolean }) {
  const [data, setData] = useState<Dashboard | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { if (PAGES_DEMO) { setData(PAGES_DASHBOARD); return } request<Dashboard>('/dashboard').then(setData).catch(e => setError(e.message)) }, [])
  const cards = [
    ['Total de peticiones', 'total', 'neutral'], ['Pendientes', 'pending', 'amber'], ['En trámite', 'in_progress', 'blue'],
    ['Resueltas', 'resolved', 'green'], ['Próximas a vencer', 'due_soon', 'amber'], ['Vencidas', 'overdue', 'red'],
  ] as const
  return <><PageHeading eyebrow="VISTA GENERAL" title="Panel de control" description="Una visión clara del trabajo en un solo lugar." icon={LayoutDashboard} />
    <div className="welcome-banner"><div><span>ESPACIO DE TRABAJO · SIAC IA</span><h2>{PAGES_DEMO ? 'Bienvenido a la demostración 👋' : `Bienvenido, ${name.split(' ')[0] || 'usuario'} 👋`}</h2><p>{PAGES_DEMO ? 'Explora el diseño con datos ficticios. Las operaciones requieren el servidor de SIAC IA.' : 'Tu centro de operaciones está listo. Explora el Agente 05 y las herramientas disponibles con datos ficticios.'}</p></div><div className="banner-sigma">S</div></div>
    {evidenceAccess && <section className="panel" style={{marginBottom:20}}><div className="panel-head"><div><h3>Entrega de equipos SIAC</h3><p>Consolida inventario, fotografías y planillas de asistencia por punto.</p></div><Files size={22}/></div><Link className="primary-button" to="/victoria/equipos">Abrir consolidador <ArrowRight size={17}/></Link></section>}
    {error && <div className="error-banner">{error}. Comprueba que el backend esté iniciado.</div>}
    {data ? <><div className="metrics-grid">{cards.map(([label, key, tone]) => <div className="metric-card" key={key}><div className={`metric-symbol ${tone}`}><Activity size={19} /></div><span>{label}</span><strong>{data.counts[key]}</strong><small>Registro de ejemplo</small></div>)}</div>
      <div className="charts-grid"><section className="panel chart-panel"><div className="panel-head"><div><h3>Peticiones por tipología</h3><p>Distribución de registros simulados</p></div><BarChart3 size={20} /></div><div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><AreaChart data={data.by_type}><defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#1976ef" stopOpacity={0.35}/><stop offset="100%" stopColor="#1976ef" stopOpacity={0}/></linearGradient></defs><CartesianGrid stroke="var(--grid)" strokeDasharray="3 5" vertical={false}/><XAxis dataKey="name" tick={{ fill: 'var(--muted)', fontSize: 11 }} axisLine={false} tickLine={false}/><YAxis tick={{ fill: 'var(--muted)', fontSize: 11 }} axisLine={false} tickLine={false}/><Tooltip contentStyle={{ background: '#fff', border: '1px solid #eadbd9', borderRadius: 12, color: '#17253d' }}/><Area type="monotone" dataKey="value" stroke="#1263dc" strokeWidth={3} fill="url(#area)" /></AreaChart></ResponsiveContainer></div></section>
      <section className="panel chart-panel"><div className="panel-head"><div><h3>Estado de peticiones</h3><p>Seguimiento de la gestión</p></div><Activity size={20} /></div><div className="donut-row"><ResponsiveContainer width="58%" height={220}><PieChart><Pie data={data.by_status} dataKey="value" innerRadius={68} outerRadius={96} paddingAngle={4} stroke="none">{data.by_status.map((_, i) => <Cell key={i} fill={COLORS[i]} />)}</Pie><Tooltip contentStyle={{ background: '#fff', border: '1px solid #eadbd9', borderRadius: 12, color: '#17253d' }}/></PieChart></ResponsiveContainer><div className="legend">{data.by_status.map((item, i) => <div key={item.name}><i style={{ background: COLORS[i] }} /> <span>{item.name}</span><b>{item.value}</b></div>)}</div></div></section></div>
      <div className="lower-grid single-panel"><section className="panel"><div className="panel-head"><div><h3>Resumen operativo</h3><p>Indicadores de muestra</p></div><CheckCircle2 size={20} /></div><div className="compliance"><span>Cumplimiento estimado</span><strong>{data.compliance}%</strong><div className="progress"><i style={{ width: `${data.compliance}%` }} /></div></div><h4>Actividad reciente</h4><div className="activity-list">{data.activity.map((line, i) => <div key={line}><span className={`activity-dot dot-${i}`} /><p>{line}<small>Ejemplo · sin datos reales</small></p></div>)}</div></section></div></> : !error && <div className="loading">Cargando panel…</div>}
  </>
}

export default function App() {
  const [name, setName] = useState(PAGES_DEMO ? 'Visitante' : sessionStorage.getItem('sigma_token') ? sessionStorage.getItem('sigma_name') || 'Usuario' : '')
  const [message, setMessage] = useState('')
  const [evidenceAccess, setEvidenceAccess] = useState(false)
  const navigate = useNavigate()
  useEffect(() => { if (!name || PAGES_DEMO) return; request<{allowed:boolean}>('/evidence/access').then(result => setEvidenceAccess(result.allowed)).catch(() => setEvidenceAccess(false)) }, [name])
  function onLogin(value: string) { setName(value); setMessage(`${value} ingresó`); navigate('/'); setTimeout(() => setMessage(''), 5000) }
  function logout() { sessionStorage.removeItem('sigma_token'); sessionStorage.removeItem('sigma_name'); setName(''); navigate('/') }
  if (!name) return <Login onLogin={onLogin} />
  return <Shell name={name} onLogout={logout} evidenceAccess={evidenceAccess}>{PAGES_DEMO && <div className="info-banner" role="status">Demostración pública con datos ficticios. El inicio de sesión, el Agente 05 y el procesamiento PDF requieren el servidor de SIAC IA.</div>}{message && <div className="toast" role="status"><CheckCircle2 size={18} /> {message}<button onClick={() => setMessage('')} aria-label="Cerrar mensaje"><X size={16}/></button></div>}<Routes><Route path="/" element={<DashboardPage name={name} evidenceAccess={evidenceAccess}/>}/><Route path="/knowledge" element={<KnowledgeCentrePage/>}/><Route path="/vayolet/knowledge" element={<KnowledgeCentrePage/>}/><Route path="/pdf-tools" element={<PdfToolsPage/>}/><Route path="/victoria/equipos" element={evidenceAccess ? <EquipmentEvidencePage/> : <Navigate to="/" replace/>}/>{COLLEAGUES.map(person => <Route key={person.to} path={person.to} element={<ColleaguePage name={person.name}/>} />)}<Route path="*" element={<Navigate to="/" replace/>}/></Routes></Shell>
}
