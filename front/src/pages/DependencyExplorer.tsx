import { useMemo, useRef, useState } from 'react'
import { BookOpen, ChevronRight, Map as MapIcon, Minus, Plus, RotateCcw, Search, Star } from 'lucide-react'
import './dependency-explorer.css'

export type Dependency = { id: number; kind: 'dependency' | 'entity' | 'rule'; version_id: number; page: number; title: string; content: string; confusion: string; exclusion: string; status: string; document: string; favorite: boolean }
type View = 'directory' | 'map' | 'compare' | 'tips'
export type Learning = { record_id: number; level: string; reviewed_at: string; next_review_at: string; review_count: number }
type Props = { items: Dependency[]; progress: Learning[]; onOpen: (item: Dependency) => void; onFavorite: (item: Dependency) => void }

function category(title: string) {
  const name = title.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toUpperCase()
  if (name.includes('SUBDIREC')) return 'Subdirecciones'
  if (name.includes('DIREC')) return 'Direcciones'
  if (name.includes('OFICINA') || name.includes('CONTROL INTERNO')) return 'Oficinas y control'
  if (name.includes('SUBSECRETAR')) return 'Subsecretarías'
  if (name.includes('COMISAR')) return 'Comisarías'
  return 'Otras'
}
const categories = ['Todas', 'Direcciones', 'Subdirecciones', 'Oficinas y control', 'Subsecretarías', 'Comisarías', 'Otras']
function excerpt(text: string, max = 145) { return text.length > max ? `${text.slice(0, max).trim()}…` : text }
function source(item: Dependency) { return `${item.document} · página ${item.page}` }

export default function DependencyExplorer({ items, progress, onOpen, onFavorite }: Props) {
  const [view, setView] = useState<View>('directory')
  const [filter, setFilter] = useState('Todas')
  const [query, setQuery] = useState('')
  const [left, setLeft] = useState('')
  const [right, setRight] = useState('')
  const [scale, setScale] = useState(1)
  const [expandedIds, setExpandedIds] = useState<number[]>([])
  const [offset, setOffset] = useState({ x: 0, y: 0 })
  const drag = useRef<{ x: number; y: number; ox: number; oy: number } | null>(null)
  const filtered = useMemo(() => items.filter(item => {
    const inCategory = filter === 'Todas' || category(item.title) === filter
    const text = `${item.title} ${item.content} ${item.confusion} ${item.exclusion}`.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
    return inCategory && query.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().split(/\s+/).every(term => text.includes(term))
  }), [items, filter, query])
  const first = items.find(item => String(item.id) === left)
  const second = items.find(item => String(item.id) === right)
  const tips = items.filter(item => item.confusion || item.exclusion || item.status === 'no_vigente')
  const levels = new Map(progress.map(row => [row.record_id, row.level]))
  function zoom(by: number) { setScale(current => Math.max(.65, Math.min(1.8, +(current + by).toFixed(2)))) }
  return <section className="dependency-explorer">
    <div className="dependency-intro"><div><h2>Dependencias y Entidades</h2><p>Centro de Conocimiento SIAC IA · {items.length} dependencias de la matriz activa. La información documental requiere validación humana.</p></div><span>Fuente: matriz institucional</span></div>
    <div className="dependency-controls"><div className="dependency-search"><Search size={17} /><input aria-label="Buscar en la matriz" placeholder="Buscar nombre, servicio, programa o advertencia…" value={query} onChange={event => setQuery(event.target.value)} /></div><div className="dependency-views">{([['directory', 'Directorio'], ['map', 'Mapa'], ['compare', 'Comparar'], ['tips', 'Advertencias']] as const).map(([id, label]) => <button key={id} type="button" className={view === id ? 'active' : ''} onClick={() => setView(id)}>{label}</button>)}</div></div>
    {view === 'directory' && <><div className="dependency-filters" aria-label="Filtrar dependencias">{categories.map(name => <button key={name} type="button" className={filter === name ? 'active' : ''} onClick={() => setFilter(name)}>{name}</button>)}</div><p className="dependency-count">{filtered.length} resultados · Las coincidencias de texto no determinan competencia.</p><div className="dependency-grid">{filtered.map(item => <article className="dependency-card" key={item.id}><div className="dependency-card-top"><span className="dependency-icon"><BookOpen size={20} /></span><button type="button" className="dependency-star" aria-label={item.favorite ? `Quitar ${item.title} de favoritos` : `Guardar ${item.title} en favoritos`} onClick={() => onFavorite(item)}><Star size={17} fill={item.favorite ? 'currentColor' : 'none'} /></button></div><span className="dependency-category">{category(item.title)} · p. {item.page}</span><h3>{item.title}</h3><p>{excerpt(item.content)}</p><small className="dependency-learning">Aprendizaje: {levels.get(item.id) === 'aprendido' ? 'aprendido' : levels.get(item.id) === 'repasar' ? 'repasar' : 'nuevo'}</small><div className="dependency-card-foot"><span className={item.status === 'no_vigente' ? 'dependency-invalid' : 'dependency-pending'}>{item.status === 'no_vigente' ? 'No vigente según fuente' : 'Pendiente de validación'}</span><button type="button" onClick={() => onOpen(item)}>Ver ficha <ChevronRight size={15} /></button></div></article>)}</div>{!filtered.length && <p className="dependency-empty">No hay coincidencias. Prueba otra palabra o categoría.</p>}</>}
    {view === 'map' && <><p className="dependency-map-note">Agrupación visual por tipo de nombre. No representa un organigrama oficial. Arrastra el mapa, usa el zoom y abre cualquier ficha.</p><div className="dependency-map-toolbar"><button onClick={() => zoom(.2)} aria-label="Ampliar mapa"><Plus size={16} /></button><button onClick={() => zoom(-.2)} aria-label="Reducir mapa"><Minus size={16} /></button><button onClick={() => { setScale(1); setOffset({ x: 0, y: 0 }) }} aria-label="Restablecer mapa"><RotateCcw size={16} /></button><span>{Math.round(scale * 100)}%</span></div><div className="dependency-map-viewport" onPointerDown={event => { if ((event.target as HTMLElement).closest('button')) return; drag.current = { x: event.clientX, y: event.clientY, ox: offset.x, oy: offset.y }; event.currentTarget.setPointerCapture(event.pointerId) }} onPointerMove={event => { if (drag.current) setOffset({ x: drag.current.ox + event.clientX - drag.current.x, y: drag.current.oy + event.clientY - drag.current.y }) }} onPointerUp={() => { drag.current = null }} onPointerCancel={() => { drag.current = null }}><div className="dependency-map-content" style={{ transform: `translate(${offset.x}px, ${offset.y}px) scale(${scale})` }}><div className="dependency-map-root"><MapIcon size={20} /> Matriz de dependencias</div><div className="dependency-map-columns">{categories.slice(1).map(name => { const group = filtered.filter(item => category(item.title) === name); return group.length ? <div className="dependency-map-group" key={name}><strong>{name}</strong>{group.map(item => <div className="dependency-map-node" key={item.id}><button type="button" onClick={() => onOpen(item)}>{item.title}<small>p. {item.page}</small></button><button type="button" className="dependency-map-expand" aria-label={`${expandedIds.includes(item.id) ? "Contraer" : "Expandir"} servicios de ${item.title}`} onClick={() => setExpandedIds(current => current.includes(item.id) ? current.filter(id => id !== item.id) : [...current, item.id])}>{expandedIds.includes(item.id) ? "Ocultar servicios" : "Ver servicios"}</button>{expandedIds.includes(item.id) && <p>{excerpt(item.content, 240)}</p>}</div>)}</div> : null })}</div></div></div></>}
    {view === 'compare' && <><p>Selecciona dos dependencias. Cada columna muestra el texto registrado en la fuente, sin inferir competencias.</p><div className="dependency-compare-select"><label>Primera dependencia<select value={left} onChange={event => setLeft(event.target.value)}><option value="">Seleccionar…</option>{items.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label><label>Segunda dependencia<select value={right} onChange={event => setRight(event.target.value)}><option value="">Seleccionar…</option>{items.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label></div>{first && second && first.id === second.id && <p className="dependency-empty">Selecciona dos dependencias diferentes.</p>}<div className="dependency-compare-grid">{first && second && first.id !== second.id && [first, second].map(item => <article className="dependency-compare-panel" key={item.id}><h3>{item.title}</h3><small>{source(item)}</small><div className="dependency-section green"><strong>Servicios que maneja</strong><p>{item.content || 'Información pendiente de validación'}</p></div><div className="dependency-section yellow"><strong>Lo confunden con</strong><p>{item.confusion || 'Información pendiente de validación'}</p></div><div className="dependency-section red"><strong>No es competencia</strong><p>{item.exclusion || 'Información pendiente de validación'}</p></div><button type="button" onClick={() => onOpen(item)}>Abrir ficha completa <ChevronRight size={15} /></button></article>)}</div></>}
    {view === 'tips' && <><p>Advertencias textuales de la matriz. Consulta la ficha completa antes de utilizarlas.</p><div className="dependency-tip-grid">{tips.filter(item => !query || filtered.includes(item)).map(item => <article key={item.id} className="dependency-tip"><h3>{item.title}</h3><small>{source(item)}</small>{item.status === 'no_vigente' && <p className="dependency-invalid">La fuente señala falta de vigencia. Validar antes de usar.</p>}{item.confusion && <div className="dependency-section yellow"><strong>Lo confunden con</strong><p>{excerpt(item.confusion, 250)}</p></div>}{item.exclusion && <div className="dependency-section red"><strong>No es competencia</strong><p>{excerpt(item.exclusion, 250)}</p></div>}<button type="button" onClick={() => onOpen(item)}>Ver advertencia completa <ChevronRight size={15} /></button></article>)}</div></>}
  </section>
}
