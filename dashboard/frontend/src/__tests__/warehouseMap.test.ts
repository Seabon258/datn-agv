import { describe, expect, it } from 'vitest'
import { DICT_4X4_50, markerGrid, markerSvg } from '@/utils/aruco'
import { clientProblems, freeIn, junctionArms, markerLabels, removeStation, renameStation, setPre, setStationId, withCargoRouting } from '@/utils/warehouseMap'
import type { StationMap } from '@/types/robot'

const base = (): StationMap => ({
  schema_version: 2,
  stations: [
    { id: 0, name: 'HOME', action: 'HOME' }, { id: 1, name: 'PICKUP', action: 'LIFT_UP', before: 'UTURN' },
    { id: 5, name: 'ZONE_A', action: 'LIFT_DOWN', cargo_type: 1 }, { id: 6, name: 'ZONE_B', action: 'LIFT_DOWN', cargo_type: 2 },
  ],
  pre_station: [{ id: 11, station_id: 1, pre_distance_m: 0.3 }, { id: 15, station_id: 5, pre_distance_m: 0.3 }],
  junctions: [{ id: 35, name: 'J1', routes: { PICKUP: 'right', ZONE_A: 'left' } }],
  cargo_routing: { 1: 'ZONE_A', 2: 'ZONE_B' },
})

describe('aruco', () => {
  it('co du 50 ma 4x4, vien den', () => {
    expect(DICT_4X4_50).toHaveLength(50)
    DICT_4X4_50.forEach((b) => expect(b).toMatch(/^[01]{16}$/))
    const g = markerGrid(0)
    expect(g[0].every(Boolean) && g[5].every(Boolean)).toBe(true)
    expect(() => markerGrid(50)).toThrow()
  })
  it('SVG dung kich thuoc mm', () => {
    const s = markerSvg(35, 50, 10)
    expect(s).toContain('width="70mm"')
    expect(s.match(/<rect /g)!.length).toBeGreaterThan(20)
  })
})

describe('so do kho', () => {
  it('ID trong', () => {
    expect(freeIn(base(), 'junction')).toEqual([36, 37, 38, 39])
    expect(freeIn(base(), 'station', 5)).toContain(5)
  })
  it('doi ID tram -> ma bao truoc doi theo', () => {
    const m = setStationId(base(), 5, 7)
    expect(m.pre_station!.find((p) => p.station_id === 7)!.id).toBe(17)
  })
  it('doi ten / xoa tram cap nhat nga re', () => {
    let m = renameStation(base(), 'ZONE_A', 'KHO_A')
    expect(m.junctions![0].routes).toEqual({ PICKUP: 'right', KHO_A: 'left' })
    m = removeStation(m, 1)
    expect(m.junctions![0].routes).toEqual({ KHO_A: 'left' })
    expect(m.pre_station!.some((p) => p.station_id === 1)).toBe(false)
  })
  it('bat/tat ma bao truoc', () => {
    expect(setPre(base(), 6, true).pre_station!.find((p) => p.id === 16)).toBeTruthy()
    expect(setPre(base(), 5, false).pre_station!.some((p) => p.id === 15)).toBe(false)
  })
  it('cargo_routing suy tu khu giao', () => {
    const m = base(); m.stations[3].cargo_type = 3
    expect(withCargoRouting(m).cargo_routing).toEqual({ 1: 'ZONE_A', 3: 'ZONE_B' })
  })
  it('loi: trung ten, trung loai hang, PICKUP sai ten', () => {
    const m = base(); m.stations[3].cargo_type = 1; m.stations[1].name = 'LAY'
    const p = clientProblems(m)
    expect(p.some((x) => x.includes('Loại hàng 1'))).toBe(true)
    expect(p.some((x) => x.includes('PICKUP'))).toBe(true)
  })
  it('nhanh nga re: chua chon -> di thang', () => {
    const { arms } = junctionArms(base().junctions![0], base().stations)
    expect(arms.right).toEqual(['PICKUP'])
    expect(arms.left).toEqual(['ZONE_A'])
    expect(arms.straight).toEqual(['HOME', 'ZONE_B'])
  })
  it('nhan in co huong re', () => {
    const j = markerLabels(base()).find((l) => l.id === 35)!
    expect(j.lines.join(' ')).toContain('rẽ phải: PICKUP')
  })
})
