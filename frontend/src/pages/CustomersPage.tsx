import { Search } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { EmptyState, ErrorState, TableSkeleton } from '../components/common/States'
import { PageHeader, Pagination, pagerProps } from '../components/common/Misc'
import { useAsync, useDebounce } from '../hooks/useAsync'
import { customerService } from '../services/misc'
import { fmtDate } from '../utils/format'

export default function CustomersPage() {
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const dq = useDebounce(q, 350)
  const { data, loading, error, reload } = useAsync(() => customerService.list({ q: dq || undefined, page, per_page: 15 }), [dq, page])

  return (
    <>
      <PageHeader title="Customers" subtitle="Customer profiles and complaint history" />
      <div className="card overflow-hidden">
        <div className="border-b border-slate-200 p-4">
          <div className="relative max-w-md">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" aria-hidden />
            <input aria-label="Search customers" className="input pl-9" placeholder="Search by name, email or ID" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} />
          </div>
        </div>
        {error ? <ErrorState message={error} onRetry={reload} /> : loading && !data ? <TableSkeleton cols={7} /> : data && data.items.length === 0 ? (
          <EmptyState title="No customers found" hint="Try a different name, email or ID." />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200">
              <thead className="bg-slate-50">
                <tr>
                  <th className="th">ID</th><th className="th">Name</th><th className="th">Email</th><th className="th">Phone</th>
                  <th className="th text-right">Total</th><th className="th text-right">Open</th><th className="th text-right">Resolved</th><th className="th">Latest complaint</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data?.items.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50">
                    <td className="td font-mono text-xs text-slate-500">{c.id}</td>
                    <td className="td"><Link className="font-medium text-blue-700 hover:underline" to={`/customers/${c.id}`}>{c.name}</Link></td>
                    <td className="td">{c.email}</td>
                    <td className="td whitespace-nowrap">{c.phone ?? '—'}</td>
                    <td className="td text-right tabular-nums">{c.total_requests}</td>
                    <td className={`td text-right tabular-nums ${c.open_requests ? 'font-medium text-amber-700' : ''}`}>{c.open_requests}</td>
                    <td className="td text-right tabular-nums">{c.resolved_requests}</td>
                    <td className="td whitespace-nowrap">{fmtDate(c.latest_complaint_at)}</td>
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
