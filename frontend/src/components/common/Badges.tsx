import { AlertOctagon, ArrowUp, Minus, ArrowDown } from 'lucide-react'
import type { Priority, Status } from '../../types'

const PRIORITY_STYLE: Record<Priority, { cls: string; Icon: typeof Minus }> = {
  Critical: { cls: 'bg-red-50 text-red-700 ring-red-200', Icon: AlertOctagon },
  High: { cls: 'bg-orange-50 text-orange-700 ring-orange-200', Icon: ArrowUp },
  Medium: { cls: 'bg-amber-50 text-amber-800 ring-amber-200', Icon: Minus },
  Low: { cls: 'bg-emerald-50 text-emerald-700 ring-emerald-200', Icon: ArrowDown },
}

export function PriorityBadge({ priority }: { priority: Priority }) {
  const { cls, Icon } = PRIORITY_STYLE[priority]
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${cls}`}>
      <Icon className="h-3 w-3" aria-hidden /> {priority}
    </span>
  )
}

const STATUS_STYLE: Record<Status, string> = {
  New: 'bg-sky-50 text-sky-700 ring-sky-200',
  Assigned: 'bg-indigo-50 text-indigo-700 ring-indigo-200',
  'In Progress': 'bg-blue-50 text-blue-700 ring-blue-200',
  'Waiting for Customer': 'bg-violet-50 text-violet-700 ring-violet-200',
  Resolved: 'bg-green-50 text-green-700 ring-green-200',
  Closed: 'bg-slate-100 text-slate-600 ring-slate-200',
}

export function StatusBadge({ status }: { status: Status }) {
  return (
    <span className={`inline-flex whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${STATUS_STYLE[status]}`}>
      {status}
    </span>
  )
}
