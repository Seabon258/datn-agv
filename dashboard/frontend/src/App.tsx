import { lazy, Suspense, useEffect, useState } from 'react'
import { HashRouter, Route, Routes } from 'react-router-dom'
import { AppLayout } from '@/components/layout/AppLayout'
import { ToastProvider } from '@/components/common/Toast'
import { Skeleton } from '@/components/ui'
import { RobotProvider, useRobot } from '@/hooks/useRobot'
import { api, ApiError } from '@/services/api'
import type { User } from '@/types/robot'
import Login from '@/pages/Login'
import Overview from '@/pages/Overview'

const AutoMission = lazy(() => import('@/pages/AutoMission'))
const MissionHistory = lazy(() => import('@/pages/MissionHistory'))
const Teleop = lazy(() => import('@/pages/Teleop'))
const WarehouseMap = lazy(() => import('@/pages/WarehouseMap'))

function Gate() {
  const { user, setUser } = useRobot()
  const [state, setState] = useState<{ loading: boolean; needSetup?: boolean; offline?: boolean }>({ loading: true })
  useEffect(() => {
    api.me().then((u) => { setUser(u); setState({ loading: false }) }).catch(async (e) => {
      if (e instanceof ApiError && e.status === 401) {
        let need = false
        try { await fetch((import.meta.env.VITE_API_BASE_URL || '') + '/api/me', { credentials: 'include' }).then((r) => r.json()).then((j) => { need = !!j.need_setup }) } catch { /* */ }
        setState({ loading: false, needSetup: need })
      } else setState({ loading: false, offline: true })
    })
  }, [setUser])
  if (state.loading) return <div className="grid h-full place-items-center"><Skeleton className="h-10 w-48" /></div>
  if (!user) return <Login onLogin={setUser} needSetup={state.needSetup} offline={state.offline} />
  const L = (C: React.ComponentType) => <Suspense fallback={<Skeleton className="h-64 w-full" />}><C /></Suspense>
  return (
    <HashRouter>
      <Routes>
        <Route element={<AppLayout />}>
          <Route index element={<Overview />} />
          <Route path="mission" element={L(AutoMission)} />
          <Route path="history" element={L(MissionHistory)} />
          <Route path="teleop" element={L(Teleop)} />
          <Route path="map" element={L(WarehouseMap)} />
          <Route path="*" element={<Overview />} />
        </Route>
      </Routes>
    </HashRouter>
  )
}

export default function App({ initialUser = null }: { initialUser?: User | null }) {
  return (
    <ToastProvider>
      <RobotProvider user={initialUser}>
        <Gate />
      </RobotProvider>
    </ToastProvider>
  )
}
