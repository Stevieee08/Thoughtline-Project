import { Eye, Flame } from 'lucide-react'
import { Link } from 'react-router-dom'
import { PriorityBadge, StatusBadge } from '../common/Badges'
import { EmptyState, TableSkeleton } from '../common/States'
import { fmtDate, fmtDateTime, relativeDue } from '../../utils/format'
import type { Ticket } from '../../types'

interface Props {
  tickets: Ticket[]
  loading?: boolean
  compact?: boolean
  emptyTitle?: string
}

export function TicketTable({ tickets, loading, compact, emptyTitle = 'No support requests found' }: Props) {
  if (loading) return <TableSkeleton cols={compact ? 5 : 8} />
  if (tickets.length === 0) return <EmptyState title={emptyTitle} hint="Try adjusting your filters or search." />

  return (
    <div className="overflow-x-auto">
      <table className="min-w-full divide-y divide-slate-200">
        <thead className="bg-slate-50">
          <tr>
            <th className="th">ID</th>
            <th className="th">Customer</th>
            <th className="th">Subject</th>
            {!compact && <th className="th">Category</th>}
            <th className="th">Priority</th>
            <th className="th">Status</th>
            {!compact && <th className="th">Assigned</th>}
            {!compact && <th className="th">Created</th>}
            <th className="th">SLA due</th>
            <th className="th text-right">Actions</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {tickets.map((t) => (
            <tr key={t.id} className="hover:bg-slate-50">
              <td className="td font-mono text-xs text-slate-500">#{t.id}</td>
              <td className="td whitespace-nowrap">
                <Link className="text-blue-700 hover:underline" to={`/customers/${t.customer_id}`}>{t.customer_name}</Link>
              </td>
              <td className="td max-w-xs">
                <Link className="line-clamp-2 font-medium text-slate-900 hover:text-blue-700" to={`/tickets/${t.id}`}>
                  {t.subject}
                </Link>
                {t.escalated && (
                  <span className="mt-0.5 inline-flex items-center gap-1 text-xs text-red-600">
                    <Flame className="h-3 w-3" aria-hidden /> Escalated
                  </span>
                )}
              </td>
              {!compact && <td className="td whitespace-nowrap">{t.category}</td>}
              <td className="td"><PriorityBadge priority={t.priority} /></td>
              <td className="td"><StatusBadge status={t.status} /></td>
              {!compact && (
                <td className="td whitespace-nowrap">
                  {t.assigned_employee_name ?? <span className="text-slate-400">Unassigned</span>}
                </td>
              )}
              {!compact && <td className="td whitespace-nowrap">{fmtDate(t.created_at)}</td>}
              <td className="td whitespace-nowrap">
                <div className={t.is_overdue ? 'font-medium text-red-600' : ''}>{fmtDateTime(t.due_at)}</div>
                {(t.is_overdue || !['Resolved', 'Closed'].includes(t.status)) && (
                  <div className={`text-xs ${t.is_overdue ? 'text-red-600' : 'text-slate-500'}`}>{relativeDue(t.due_at, t.is_overdue)}</div>
                )}
              </td>
              <td className="td text-right">
                <Link to={`/tickets/${t.id}`} className="btn-secondary px-2 py-1 text-xs" aria-label={`View ticket ${t.id}`}>
                  <Eye className="h-3.5 w-3.5" aria-hidden /> View
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
