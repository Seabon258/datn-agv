import type { ReactNode } from 'react'
import { PolarAngleAxis, RadialBar, RadialBarChart, ResponsiveContainer } from 'recharts'

/** Dong ho cung tron (Recharts). value = null -> chi ve nen xam (khong co du lieu). */
export function RadialStat({ value, max, color, icon, label, text, sub }: {
  value: number | null; max: number; color: string; icon: ReactNode; label: string; text: ReactNode; sub?: ReactNode
}) {
  const v = value == null ? 0 : Math.max(0, Math.min(max, value))
  return (
    <div className="flex min-w-0 flex-col items-center">
      <div className="relative h-[92px] w-full max-w-[120px]">
        <ResponsiveContainer width="100%" height="100%">
          <RadialBarChart data={[{ v }]} innerRadius="78%" outerRadius="100%" startAngle={200} endAngle={-20} barSize={10}>
            <PolarAngleAxis type="number" domain={[0, max]} tick={false} axisLine={false} />
            <RadialBar dataKey="v" cornerRadius={8} fill={color} background={{ fill: '#E8EDF3' }} isAnimationActive={false} />
          </RadialBarChart>
        </ResponsiveContainer>
        <div className="absolute inset-0 grid place-items-center pt-1 text-ink-muted [&>svg]:h-6 [&>svg]:w-6" style={{ color: value == null ? '#8691A3' : color }}>{icon}</div>
      </div>
      <div className="-mt-2 text-[13px] text-ink-muted">{label}</div>
      <div className="whitespace-nowrap text-[16px] font-bold tabular text-ink">{text}</div>
      <div className="h-4 whitespace-nowrap text-[11px]">{sub}</div>
    </div>
  )
}
