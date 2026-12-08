import { CameraOff, Circle, QrCode, ScanEye, Spline, UserRound } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Card, CardHeader, Dot } from '@/components/ui'
import { api } from '@/services/api'
import type { Cam2Info } from '@/types/robot'
import { cn } from '@/utils/format'

/** Camera 2 (Pi Camera Module 3) + YOLOv8n nhan dien nguoi. Chi hien thi, KHONG dieu khien xe.
 *  Moi lan tai anh, backend cham file "demand" -> pi/cam2_person.py chi bat camera + YOLO khi co nguoi xem. */
export function Cam2Person({ className, fps = 3 }: { className?: string; fps?: number }) {
  const [src, setSrc] = useState<string | null>(null)
  const [ok, setOk] = useState(false)
  const [info, setInfo] = useState<Cam2Info | null>(null)
  const busy = useRef(false)
  const urlRef = useRef<string | null>(null)

  useEffect(() => {
    let alive = true
    const tick = async () => {
      if (busy.current || document.hidden) return
      busy.current = true
      try {
        const r = await fetch(api.cam2Url() + '?t=' + Date.now(), { credentials: 'include', cache: 'no-store' })
        if (!r.ok) throw new Error('offline')
        const url = URL.createObjectURL(await r.blob())
        if (!alive) { URL.revokeObjectURL(url); return }
        if (urlRef.current) URL.revokeObjectURL(urlRef.current)
        urlRef.current = url
        setSrc(url)
        setOk(true)
        setInfo(await api.cam2())
      } catch {
        if (alive) setOk(false)
      } finally {
        busy.current = false
      }
    }
    tick()
    const t = window.setInterval(tick, 1000 / fps)
    return () => { alive = false; clearInterval(t) }
  }, [fps])

  useEffect(() => () => { if (urlRef.current) URL.revokeObjectURL(urlRef.current) }, [])

  const live = ok && !!info?.online
  const n = info?.n_person ?? 0
  const qrFresh = !!info?.qr && Date.now() / 1000 - info.qr.ts < 10
  return (
    <Card className={cn('flex flex-col', className)}>
      <CardHeader icon={<ScanEye />} title="Camera 2 · YOLO · QR · line phụ"
        right={<span className={cn('flex items-center gap-1.5 font-semibold', live ? 'text-success' : 'text-ink-dim')}><Dot tone={live ? 'success' : 'muted'} pulse={live} />{live ? 'Live' : 'Offline'}</span>} />
      <div className="relative mx-4 mb-2 flex-1 overflow-hidden rounded-lg border border-border bg-[#05090f]" style={{ minHeight: 200 }}>
        {live && src ? (
          <img src={src} alt="Camera 2 nhận diện người" className="absolute inset-0 h-full w-full object-contain" />
        ) : (
          <div className="absolute inset-0 grid place-items-center text-center">
            <div>
              <CameraOff className="mx-auto h-10 w-10 text-ink-dim" />
              <div className="mt-2 text-sm font-bold tracking-widest text-ink-muted">CAMERA 2 OFFLINE</div>
              <div className="mt-1 text-xs text-ink-dim">Đang bật camera… (dịch vụ agv-cam2 chỉ chạy khi có người xem)</div>
            </div>
          </div>
        )}
        {live && (
          <div className="absolute bottom-2.5 left-2.5 right-2.5 flex flex-wrap gap-1.5 text-xs font-semibold">
            <span className={cn('flex items-center gap-1.5 rounded-full px-3 py-1 backdrop-blur', n > 0 ? 'bg-danger/80 text-white' : 'bg-black/55 text-success')}>
              <UserRound className="h-4 w-4" />{n > 0 ? `${n} người` : 'Không có người'}
            </span>
            {qrFresh && (
              <span className="flex items-center gap-1.5 rounded-full bg-black/60 px-3 py-1 text-[#e879f9] backdrop-blur">
                <QrCode className="h-4 w-4" />{info?.qr?.cargo_type != null ? `Hàng loại ${info.qr.cargo_type}` : `QR: ${info?.qr?.text}`}
              </span>
            )}
            {info?.line && (
              <span className={cn('flex items-center gap-1.5 rounded-full bg-black/55 px-3 py-1 backdrop-blur', info.line.found ? 'text-success' : 'text-ink-dim')}>
                <Spline className="h-4 w-4" />{info.line.found ? `Line ${info.line.off_mm! > 0 ? '+' : ''}${info.line.off_mm?.toFixed(0)} mm` : 'Không thấy line'}
              </span>
            )}
            {info?.recording && (
              <span className="ml-auto flex items-center gap-1.5 rounded-full bg-black/60 px-3 py-1 text-danger backdrop-blur">
                <Circle className="h-3 w-3 fill-current" />REC chuyến {info.trip_id}
              </span>
            )}
          </div>
        )}
      </div>
      <div className="mx-4 mb-3 flex justify-between text-[11px] text-ink-dim tabular">
        <span>{info?.model ?? 'YOLOv8n'} · OpenCV DNN (CPU)</span>
        <span>{live ? `${info?.fps?.toFixed(1) ?? '—'} khung/s · suy luận ${info?.infer_ms?.toFixed(0) ?? '—'} ms` : 'chỉ hiển thị, không điều khiển xe'}</span>
      </div>
    </Card>
  )
}
