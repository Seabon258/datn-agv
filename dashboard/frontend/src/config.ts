// Hang so giao dien. So lieu thiet ke lay tu tai lieu do an, KHONG phai so do.
export const DESIGN = {
  /** Tai khung xe chiu duoc (kg): hang dat len than xe tai quay thu cong (user 10/12/2026). */
  maxPayloadKg: 15,
  /** Tai NANG toi da tai quay tu dong PICKUP (kg) (user 10/12/2026). null = chua co -> giao dien canh bao. */
  verifiedLiftKg: 4 as number | null,
  /** Bang dien ap -> % ac quy 12 V (giong pi/db.py SOC_TABLE). Chi dung khi CO dien ap do duoc. */
  socTable: [[11.3, 0], [11.51, 10], [11.66, 20], [11.81, 30], [11.96, 40], [12.1, 50], [12.24, 60], [12.37, 70], [12.5, 80], [12.62, 90], [12.73, 100]] as [number, number][],
  /** Dien ap duoi muc nay = mach do pin ho / chua do (pi/config.yaml battery.sensor_min_v). */
  batterySensorMinV: 6,
}

export function batteryPercent(v?: number | null): number | null {
  if (v == null || v < DESIGN.batterySensorMinV) return null
  const t = DESIGN.socTable
  if (v <= t[0][0]) return 0
  for (let i = 1; i < t.length; i++) {
    if (v <= t[i][0]) return t[i - 1][1] + ((t[i][1] - t[i - 1][1]) * (v - t[i - 1][0])) / (t[i][0] - t[i - 1][0])
  }
  return 100
}
