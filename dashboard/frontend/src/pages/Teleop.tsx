// Lai tay (14/12): tach khoi Tong quan theo yeu cau user. Ban phim W/A/S/D/Q/E + nang/ha; camera de nhin khi lai.
import { PageTitle } from '@/components/layout/AppLayout'
import { CameraPreview } from '@/components/sensors/CameraPreview'
import { StopReason } from '@/components/dashboard/StopReason'
import { TeleopCard } from '@/components/controls/TeleopCard'

export default function Teleop() {
  return (
    <div className="space-y-4">
      <PageTitle title="Lái tay" sub="Điều khiển xe bằng bàn phím và nâng/hạ càng. Xe tự dừng khi nhả phím, mất mạng hoặc có vật cản." />
      <StopReason />
      <div className="grid gap-4 xl:grid-cols-12">
        <TeleopCard className="xl:col-span-7" />
        <CameraPreview className="min-h-[300px] xl:col-span-5" />
      </div>
    </div>
  )
}
