import { useEffect, useRef, useState } from 'react'
import { Eraser, PenLine, Upload } from 'lucide-react'
import './signature.css'

type Props = { onChange: (file: File | null) => void; onError: (message: string) => void }

export default function SignatureInput({ onChange, onError }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const drawingRef = useRef(false)
  const [mode, setMode] = useState<'draw' | 'upload'>('draw')
  const [uploaded, setUploaded] = useState<File | null>(null)
  const [preview, setPreview] = useState('')

  useEffect(() => {
    if (!uploaded) { setPreview(''); return }
    const url = URL.createObjectURL(uploaded)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [uploaded])

  function changeMode(next: 'draw' | 'upload') {
    setMode(next); setUploaded(null); clear(); onError('')
  }
  function clear() {
    const canvas = canvasRef.current
    canvas?.getContext('2d')?.clearRect(0, 0, canvas.width, canvas.height)
    onChange(null)
  }
  function point(event: React.PointerEvent<HTMLCanvasElement>) {
    const canvas = event.currentTarget
    const rect = canvas.getBoundingClientRect()
    return { x: (event.clientX - rect.left) * canvas.width / rect.width, y: (event.clientY - rect.top) * canvas.height / rect.height }
  }
  function start(event: React.PointerEvent<HTMLCanvasElement>) {
    event.currentTarget.setPointerCapture(event.pointerId)
    drawingRef.current = true
    const context = event.currentTarget.getContext('2d')
    if (!context) return
    const { x, y } = point(event)
    context.strokeStyle = '#17243a'; context.fillStyle = '#17243a'; context.lineWidth = 3; context.lineCap = 'round'; context.lineJoin = 'round'
    context.beginPath(); context.arc(x, y, 1.5, 0, Math.PI * 2); context.fill()
    context.beginPath(); context.moveTo(x, y)
  }
  function move(event: React.PointerEvent<HTMLCanvasElement>) {
    if (!drawingRef.current) return
    const context = event.currentTarget.getContext('2d')
    if (!context) return
    const { x, y } = point(event)
    context.lineTo(x, y); context.stroke()
  }
  function finish() {
    if (!drawingRef.current) return
    drawingRef.current = false
    canvasRef.current?.toBlob(blob => {
      if (blob) onChange(new File([blob], 'firma-dibujada.png', { type: 'image/png' }))
    }, 'image/png')
  }
  function upload(file: File | undefined) {
    if (!file) return
    if (!/\.(png|jpe?g|webp)$/i.test(file.name) || file.size > 5 * 1024 * 1024) {
      setUploaded(null); onChange(null); onError('Usa una imagen PNG, JPG o WebP de máximo 5 MB.'); return
    }
    setUploaded(file); onChange(file); onError('')
  }

  return <div className="signature-input"><div className="signature-tabs"><button type="button" className={mode === 'draw' ? 'active' : ''} onClick={() => changeMode('draw')}><PenLine size={16} /> Dibujar firma</button><button type="button" className={mode === 'upload' ? 'active' : ''} onClick={() => changeMode('upload')}><Upload size={16} /> Cargar imagen</button></div>
    {mode === 'draw' ? <><canvas ref={canvasRef} width={600} height={190} className="signature-canvas" onPointerDown={start} onPointerMove={move} onPointerUp={finish} onPointerCancel={finish} aria-label="Área para dibujar la firma" /><button type="button" className="signature-clear" onClick={clear}><Eraser size={15} /> Limpiar firma</button></> : <><label className="signature-upload">Imagen de firma<input type="file" accept="image/png,image/jpeg,image/webp" onChange={event => { upload(event.target.files?.[0]); event.target.value = '' }} /></label>{preview && <img className="signature-upload-preview" src={preview} alt="Firma cargada" />}</>}
    <p>Firma visual sobre el PDF. No equivale a una firma digital con certificado.</p>
  </div>
}
