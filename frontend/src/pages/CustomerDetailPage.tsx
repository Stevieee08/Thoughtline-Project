import { ArrowLeft, Mail, Phone, Plus, Repeat } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ErrorState, Skeleton } from '../components/common/States'
import { Pagination, StatCard, pagerProps } from '../components/common/Misc'
import { CreateTicketModal } from '../components/tickets/CreateTicketModal'
import { TicketTable } from '../components/tickets/TicketTable'
import { useToast } from '../context/ToastContext'
import { useAsync } from '../hooks/useAsync'
import { customerService } from '../services/misc'
import { fmtDate } from '../utils/format'
import type { Ticket } from '../types'

export default function CustomerDetailPage() {
  const id = Number(useParams().id)
  const navigate = useNavigate()
  const toast = useToast()
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const profile = useAsync(() => customerService.get(id), [id])
  const history = useAsync(() => customerService.requests(id, page), [id, page])

  if (profile.loading && !profile.data) return <div role="status" aria-label="Loading customer" className="space-y-4"><Skeleton className="h-10 w-64" /><Skeleton className="h-32" /></div>
  if (profile.error || !profile.data) return <ErrorState message={profile.error ?? 'Customer not found'} onRetry={profile.reload} />
  const c = profile.data

  return (
    <>
      <Link to="/customers" className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" aria-hidden /> Back to customers</Link>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-mono text-xs text-slate-500">Customer ID {c.id}</p>
          <h1 className="text-xl font-semibold text-slate-900">{c.name}</h1>
          <div className="mt-1 flex flex-wrap gap-4 text-sm text-slate-600">
            <span className="inline-flex items-center gap-1"><Mail className="h-3.5 w-3.5" aria-hidden />{c.email}</span>
            {c.phone && <span className="inline-flex items-center gap-1"><Phone className="h-3.5 w-3.5" aria-hidden />{c.phone}</span>}
            <span>Customer since {fmtDate(c.created_at)}</span>
          </div>
        </div>
        <button className="btn-primary" onClick={() => setCreating(true)}><Plus className="h-4 w-4" aria-hidden /> New request</button>
      </div>

      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="Total requests" value={c.total_requests ?? 0} />
        <StatCard label="Open requests" value={c.open_requests ?? 0} tone="amber" />
        <StatCard label="Resolved" value={c.resolved_requests ?? 0} tone="green" />
        <StatCard label="Latest complaint" value={fmtDate(c.latest_complaint_at)} />
      </div>

      {c.repeated_categories.length > 0 && (
        <div className="mb-6 flex flex-wrap items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900" role="note">
          <Repeat className="h-4 w-4" aria-hidden />
          <span className="font-medium">Repeated complaint categories:</span>
          {c.repeated_categories.map((r) => <span key={r.category} className="rounded-full bg-white px-2 py-0.5 text-xs ring-1 ring-amber-200">{r.category} × {r.count}</span>)}
        </div>
      )}

      <section className="card mb-6 overflow-hidden" aria-label="Current unresolved problems">
        <div className="border-b border-slate-200 px-4 py-3"><h2 className="text-sm font-semibold text-slate-900">Current unresolved problems ({c.open_complaints.length})</h2></div>
        <TicketTable compact tickets={c.open_complaints} emptyTitle="No unresolved problems" />
      </section>

      <section className="card mb-6 overflow-hidden" aria-label="Recently resolved issues">
        <div className="border-b border-slate-200 px-4 py-3"><h2 className="text-sm font-semibold text-slate-900">Recently resolved issues</h2></div>
        <TicketTable compact tickets={c.recently_resolved} emptyTitle="Nothing resolved recently" />
      </section>

      <section className="card overflow-hidden" aria-label="Complete ticket history">
        <div className="border-b border-slate-200 px-4 py-3"><h2 className="text-sm font-semibold text-slate-900">Complete ticket history</h2></div>
        {history.error ? <ErrorState message={history.error} onRetry={history.reload} /> : <TicketTable tickets={history.data?.items ?? []} loading={history.loading && !history.data} />}
        {history.data && <Pagination {...pagerProps(history.data)} onPage={setPage} />}
      </section>

      <CreateTicketModal
        key={creating ? 'open' : 'closed'}
        open={creating}
        defaultCustomer={c}
        onClose={() => setCreating(false)}
        onCreated={(t: Ticket) => { setCreating(false); toast.success(`Request #${t.id} created`); navigate(`/tickets/${t.id}`) }}
      />
    </>
  )
}
