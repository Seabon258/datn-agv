import { CameraPreview } from '@/components/sensors/CameraPreview'
import { Cam2Person } from '@/components/sensors/Cam2Person'
import { CargoBanner } from '@/components/dashboard/CargoBanner'
import { MissionProgress } from '@/components/dashboard/MissionProgress'
import { RecentEvents } from '@/components/dashboard/RecentEvents'
import { StatusCards } from '@/components/dashboard/StatusCards'
import { StopReason } from '@/components/dashboard/StopReason'
import { TodayStats } from '@/components/dashboard/TodayStats'
import { QuickControl } from '@/components/controls/ControlPad'

// Tong quan GON (2026-12-01): [vi sao xe dung / cho dat hang] + trang thai + tien trinh + camera + dieu khien + su kien + hom nay
export default function Overview() {
  return (
    <div className="space-y-4">
      <CargoBanner />
      <StopReason />
      <StatusCards />
      <div className="grid gap-4 xl:grid-cols-12">
        <MissionProgress className="min-h-[300px] xl:col-span-4" />
        <CameraPreview className="min-h-[300px] xl:col-span-5" />
        <QuickControl className="min-h-[300px] xl:col-span-3" />
      </div>
      <div className="grid gap-4 xl:grid-cols-12">
        <Cam2Person className="min-h-[300px] xl:col-span-4" />
        <RecentEvents className="min-h-[220px] xl:col-span-5" />
        <TodayStats className="min-h-[220px] xl:col-span-3" />
      </div>
    </div>
  )
}
