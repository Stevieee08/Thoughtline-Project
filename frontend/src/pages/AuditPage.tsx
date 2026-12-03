import { useState } from 'react'
import { EmptyState, ErrorState, TableSkeleton } from '../components/common/States'
import { PageHeader, Pagination, pagerProps } from '../components/common/Misc'
import { useAsync } from '../hooks/useAsync'
import { adminService } from '../services/misc'
import { fmtDateTime } from '../utils/format'

const FILTERS = [['', 'All actions'], ['request.', 'Ticket changes'], ['auth.', 'Authentication'], ['employee.', 'Employees'], ['sla.', 'SLA rules'], ['ai.', 'AI assistant']]

export default function AuditPage() {
  const [page, setPage] = useState(1)
  const [action, setAction] = useState('')
  const { data, loading, error, reload } = useAsync(() => adminService.auditLogs(page, action), [page, action])

  return (
    <>
      <PageHeader title="Audit Log" subtitle="Immutable record of important actions" actions={
        <select aria-label="Filter audit log" className="input py-1.5" value={action} onChange={(e) => { setAction(e.target.value); setPage(1) }}>
          {FILTERS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      } />
      <div className="card overflow-hidden">
        {error ? <ErrorState message={error} onRetry={reload} /> : loading && !data ? <TableSkeleton cols={5} /> : data && data.items.length === 0 ? <EmptyState title="No audit entries" /> : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200">
              <thead className="bg-slate-50"><tr><th className="th">Time</th><th className="th">Employee</th><th className="th">Action</th><th className="th">Entity</th><th className="th">Details</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {data?.items.map((a) => (
                  <tr key={a.id}>
                    <td className="td whitespace-nowrap">{fmtDateTime(a.created_at)}</td>
                    <td className="td">{a.employee_name ?? 'System'}</td>
                    <td className="td"><code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">{a.action}</code></td>
                    <td className="td whitespace-nowrap">{a.entity_type}{a.entity_id ? ` #${a.entity_id}` : ''}</td>
                    <td className="td max-w-md truncate text-xs text-slate-500" title={a.details ?? ''}>{a.details}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && <Pagination {...pagerProps(data)} onPage={setPage} />}
      </div>
    </>
  )
}
