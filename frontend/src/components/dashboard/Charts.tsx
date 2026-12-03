import { useState, type ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { BarChart3, Table2 } from 'lucide-react'
import { ErrorState, Skeleton } from '../common/States'
import type { DistItem } from '../../types'

// Chart tokens (light surface). Ink + hairlines per the data-viz palette reference.
const INK = '#666666'
const GRID = '#e7e7e7'
const BASELINE = '#c2c2c2'
const SERIES_1 = '#257de0'
// Severity ramp reuses the fixed status palette; every bar is also named on the axis (never color-alone).
export const PRIORITY_COLORS: Record<string, string> = {
  Critical: '#dc3c3d', High: '#f18a59', Medium: '#fbb315', Low: '#84b9f3',
}

function ChartTooltip({ active, payload, unit }: { active?: boolean; payload?: { payload: DistItem }[]; unit: string }) {
  if (!active || !payload?.length) return null
  const d = payload[0].payload
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-md">
      <div className="font-medium text-slate-900">{d.name}</div>
      <div className="text-slate-600">{d.count} {unit}</div>
    </div>
  )
}

interface Props {
  title: string
  subtitle?: string
  data: DistItem[] | null
  loading: boolean
  error: string | null
  onRetry: () => void
  colorFor?: (name: string) => string
  labelWidth?: number
  onBarClick?: (name: string) => void
}

export function DistributionChart({ title, subtitle, data, loading, error, onRetry, colorFor, labelWidth = 120, onBarClick }: Props) {
  const [asTable, setAsTable] = useState(false)
  let body: ReactNode
  if (error) body = <ErrorState message={error} onRetry={onRetry} />
  else if (loading && !data) body = <Skeleton className="h-56" />
  else if (!data || data.every((d) => d.count === 0)) body = <p className="py-16 text-center text-sm text-slate-500">No requests to chart yet.</p>
  else if (asTable)
    body = (
      <table className="w-full text-sm">
        <thead><tr><th className="th px-0">{title.split(' by ')[0]}</th><th className="th px-0 text-right">Requests</th></tr></thead>
        <tbody>{data.map((d) => <tr key={d.name} className="border-t border-slate-100"><td className="py-1.5">{d.name}</td><td className="py-1.5 text-right tabular-nums">{d.count}</td></tr>)}</tbody>
      </table>
    )
  else
    body = (
      <div role="img" aria-label={`${title}: ${data.map((d) => `${d.name} ${d.count}`).join(', ')}`} className="h-60">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ top: 4, right: 36, bottom: 0, left: 0 }} barCategoryGap={10}>
            <CartesianGrid horizontal={false} stroke={GRID} />
            <XAxis type="number" allowDecimals={false} stroke={BASELINE} tick={{ fill: INK, fontSize: 11 }} tickLine={false} />
            <YAxis type="category" dataKey="name" width={labelWidth} stroke={BASELINE} tick={{ fill: INK, fontSize: 12 }} tickLine={false} />
            <Tooltip cursor={{ fill: 'rgba(11,11,11,0.04)' }} content={<ChartTooltip unit="requests" />} />
            <Bar dataKey="count" barSize={14} radius={[0, 4, 4, 0]} onClick={(d) => onBarClick?.((d as unknown as DistItem).name)} cursor={onBarClick ? 'pointer' : undefined}>
              {data.map((d) => <Cell key={d.name} fill={colorFor ? colorFor(d.name) : SERIES_1} />)}
              <LabelList dataKey="count" position="right" fill="#191919" fontSize={12} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    )

  return (
    <section className="card p-4" aria-label={title}>
      <div className="mb-3 flex items-start justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
          {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
        </div>
        <button className="btn-secondary px-2 py-1 text-xs" onClick={() => setAsTable((v) => !v)} aria-pressed={asTable}>
          {asTable ? <BarChart3 className="h-3.5 w-3.5" aria-hidden /> : <Table2 className="h-3.5 w-3.5" aria-hidden />}
          {asTable ? 'Chart' : 'Table'}
        </button>
      </div>
      {body}
    </section>
  )
}
