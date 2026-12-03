import { ArrowRightLeft, FilePlus2, Flame, MessageSquare, Signal, UserCheck } from 'lucide-react'
import { fmtDateTime } from '../../utils/format'
import type { HistoryItem } from '../../types'

const ICONS: Record<string, typeof MessageSquare> = {
  created: FilePlus2, status_change: ArrowRightLeft, priority_change: Signal,
  assignment: UserCheck, comment: MessageSquare, escalation: Flame, update: ArrowRightLeft,
}

function describe(h: HistoryItem, nameOf: (id: number | null) => string): string {
  switch (h.event_type) {
    case 'created': return `Ticket created (priority ${h.new_priority})`
    case 'status_change': return `Status changed: ${h.previous_status} → ${h.new_status}`
    case 'priority_change': return `Priority changed: ${h.previous_priority} → ${h.new_priority}`
    case 'assignment':
      return h.new_assignee_id ? `Assigned to ${nameOf(h.new_assignee_id)}` : 'Unassigned'
    case 'escalation': return `Escalated (priority ${h.previous_priority} → ${h.new_priority})`
    case 'comment': return 'Internal note'
    default: return h.comment ?? 'Updated'
  }
}

export function HistoryTimeline({ items, nameOf }: { items: HistoryItem[]; nameOf: (id: number | null) => string }) {
  return (
    <ol className="space-y-4" aria-label="Activity history">
      {items.map((h) => {
        const Icon = ICONS[h.event_type] ?? ArrowRightLeft
        return (
          <li key={h.id} className="flex gap-3">
            <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-100 text-slate-500">
              <Icon className="h-3.5 w-3.5" aria-hidden />
            </span>
            <div className="min-w-0 flex-1 text-sm">
              <p className="text-slate-800">{describe(h, nameOf)}</p>
              {h.comment && h.event_type !== 'created' && h.event_type !== 'update' && (
                <p className="mt-1 whitespace-pre-wrap rounded-lg bg-slate-50 px-3 py-2 text-slate-700">{h.comment}</p>
              )}
              {h.override_reason && (
                <p className="mt-1 text-xs text-amber-700">AI override reason: {h.override_reason}</p>
              )}
              <p className="mt-0.5 text-xs text-slate-500">{h.updated_by_name} · {fmtDateTime(h.created_at)}</p>
            </div>
          </li>
        )
      })}
    </ol>
  )
}
