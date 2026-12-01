import { describe, expect, it } from 'vitest'
import { batteryPercent } from '@/config'
import { missionSteps, parsePlan, routeNodes, shortestPath } from '@/hooks/useMission'
import { robotPhase } from '@/utils/format'
import { runStart } from '@/components/dashboard/SystemStats'
import type { StationsResponse } from '@/types/robot'

const ST: StationsResponse = {
  stations: [
    { id: 0, name: 'HOME', action: 'HOME' }, { id: 1, name: 'PICKUP', action: 'LIFT_UP' },
    { id: 6, name: 'ZONE_B', action: 'LIFT_DOWN' }, { id: 7, name: 'ZONE_C', action: 'LIFT_DOWN' },
  ],
  cargo_routing: { '2': 'ZONE_B' },
  layout: {},
}
const EDGES: [string, string][] = [['HOME', 'PICKUP'], ['PICKUP', 'J1'], ['J1', 'ZONE_B'], ['J1', 'J2'], ['J2', 'ZONE_C']]

describe('lo trinh', () => {
  it('tach chuoi mission cua xe', () => {
    expect(parsePlan('PICKUP -> ZONE_B -> HOME')).toEqual(['PICKUP', 'ZONE_B', 'HOME'])
    expect(parsePlan('')).toEqual([])
  })
  it('duong ngan nhat va noi lo trinh qua nga re', () => {
    expect(shortestPath(EDGES, 'HOME', 'ZONE_C')).toEqual(['HOME', 'PICKUP', 'J1', 'J2', 'ZONE_C'])
    expect(routeNodes(EDGES, ['PICKUP', 'ZONE_B', 'HOME'])).toEqual(['PICKUP', 'J1', 'ZONE_B', 'J1', 'PICKUP', 'HOME'])
    expect(shortestPath(EDGES, 'HOME', 'KHONG_CO')).toEqual([])
  })
  it('buoc nhiem vu theo tram dich; bo ma don khong phai tram', () => {
    const s = missionSteps({ mission: 'D1-001 -> PICKUP -> ZONE_B', target_station: 'ZONE_B', state: 'FOLLOW_LINE' }, ST)
    expect(s.map((x) => [x.label, x.state])).toEqual([
      ['Di chuyển tới PICKUP', 'done'], ['Nhận hàng & nâng tại PICKUP', 'done'],
      ['Di chuyển tới ZONE_B', 'active'], ['Giao hàng & hạ tại ZONE_B', 'pending'],
    ])
    const lifting = missionSteps({ mission: 'PICKUP -> ZONE_B', target_station: 'ZONE_B', state: 'NANG_HA' }, ST)
    expect(lifting[3].state).toBe('active')
    expect(missionSteps({ mission: 'PICKUP -> ZONE_B', target_station: 'ZONE_B', state: 'LINE_LOST' }, ST, true)[2].state).toBe('failed')
  })
})

describe('khong bia so lieu', () => {
  it('pin: chi co % khi co dien ap do duoc', () => {
    expect(batteryPercent(null)).toBeNull()
    expect(batteryPercent(1.14)).toBeNull()          // mach do pin ho
    expect(batteryPercent(12.1)).toBe(50)
    expect(batteryPercent(13.5)).toBe(100)
  })
  it('trang thai tong quat', () => {
    expect(robotPhase('FOLLOW_LINE', false, true).phase).toBe('RUNNING')
    expect(robotPhase('IDLE', false, true).phase).toBe('IDLE')
    expect(robotPhase('FOLLOW_LINE', true, true).phase).toBe('STOPPED')
    expect(robotPhase('LINE_LOST', false, true).phase).toBe('ERROR')
    expect(robotPhase('FOLLOW_LINE', false, false).phase).toBe('OFFLINE')
  })
  it('run_key cua xe -> thoi diem bat dau phien', () => {
    expect(runStart('20261128-003000')).toBe(new Date(2026, 10, 28, 0, 30, 0).getTime() / 1000)
    expect(runStart('sim-abc')).toBeNull()
  })
})

describe('StopReason: dich su kien xe sang cau de hieu', () => {
  it('vat can co huong + khoang cach', async () => {
    const { friendly } = await import('@/components/dashboard/StopReason')
    expect(friendly('VAT CAN o 11 gio 30, cach mui xe 146 mm (LiDAR) -> dung cho')).toBe('Có vật ở hướng 11 giờ 30, cách mũi xe 15 cm')
    expect(friendly('vat can sat xe 15 s -> dung')).toBe('vat can sat xe 15 s → dung')
  })
})
