import { Camera, CameraOff, CircleCheck, CircleX } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Card, CardHeader, Dot } from '@/components/ui'
import { useRobot } from '@/hooks/useRobot'
import { api } from '@/services/api'
import { cn } from '@/utils/format'

/** Anh camera bam line THAT (/api/camera.jpg). Chi tai khi xe online va trang dang hien; khong co anh -> CAMERA OFFLINE. */
export function CameraPreview({ className, fps = 5 }: { className?: string; fps?: number }) {
  const { status, robotOnline } = useRobot()
  const [src, setSrc] = useState<string | null>(null)
  const [ok, setOk] = useState(false)
  const busy = useRef(false)
  const urlRef = useRef<string | null>(null)

  useEffect(() => {
    if (!robotOnline) { setOk(false); return }
    let alive = true
    const tick = async () => {
      if (busy.current || document.hidden) return
      busy.current = true
      try {
        const r = await fetch(api.cameraUrl() + '?t=' + Date.now(), { credentials: 'include', cache: 'no-store' })
        if (!r.ok) throw new Error('offline')
        const url = URL.createObjectURL(await r.blob())
        if (!alive) { URL.revokeObjectURL(url); return }
        if (urlRef.current) URL.revokeObjectURL(urlRef.current)
        urlRef.current = url
        setSrc(url)
        setOk(true)
      } catch {
        if (alive) setOk(false)
      } finally {
        busy.current = false
      }
    }
    tick()
    const t = window.setInterval(tick, 1000 / fps)
    return () => { alive = false; clearInterval(t) }
  }, [robotOnline, fps])

  useEffect(() => () => { if (urlRef.current) URL.revokeObjectURL(urlRef.current) }, [])

  const d = status?.data ?? {}
  const live = ok && robotOnline
  return (
    <Card className={cn('flex flex-col', className)}>
      <CardHeader icon={<Camera />} title="Camera"
        right={<span className={cn('flex items-center gap-1.5 font-semibold', live ? 'text-success' : 'text-ink-dim')}><Dot tone={live ? 'success' : 'muted'} pulse={live} />{live ? 'Live' : 'Offline'}</span>} />
      <div className="relative mx-4 mb-4 flex-1 overflow-hidden rounded-lg border border-border bg-[#05090f]" style={{ minHeight: 220 }}>
        {live && src ? (
          <img src={src} alt="Camera bám line" className="absolute inset-0 h-full w-full object-contain" />
        ) : (
          <div className="absolute inset-0 grid place-items-center text-center">
            <div>
              <CameraOff className="mx-auto h-10 w-10 text-ink-dim" />
              <div className="mt-2 text-sm font-bold tracking-widest text-ink-muted">CAMERA OFFLINE</div>
              <div className="mt-1 text-xs text-ink-dim">{robotOnline ? 'Xe online nhưng chưa có ảnh (chỉ phát khi đang chạy chuyến)' : 'Xe chưa gửi dữ liệu'}</div>
            </div>
          </div>
        )}
        {live && (
          <>
            <div className={cn('absolute bottom-2.5 left-2.5 flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold backdrop-blur',
              d.line_found ? 'bg-black/55 text-success' : 'bg-black/55 text-danger')}>
              {d.line_found ? <CircleCheck className="h-4 w-4" /> : <CircleX className="h-4 w-4" />}
              {d.line_found ? 'Line Detected' : 'Line Lost'}
              {d.line_found && d.lateral_error_cm != null && <span className="ml-1 text-ink-muted tabular">· {d.lateral_error_cm > 0 ? '+' : ''}{d.lateral_error_cm.toFixed(1)} cm</span>}
            </div>
            <div className="absolute bottom-2.5 right-2.5 rounded-full bg-black/55 px-3 py-1 text-xs font-semibold text-ink tabular backdrop-blur">
              FPS: {d.fps_line != null ? Math.round(d.fps_line) : '—'}
            </div>
          </>
        )}
      </div>
    </Card>
  )
}
