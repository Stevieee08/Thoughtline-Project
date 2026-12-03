import { AlertTriangle, CheckCircle2, Clock, Flame, Inbox, ListChecks, Loader, Ticket as TicketIcon, UserX, Hourglass } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { DistributionChart, PRIORITY_COLORS } from '../components/dashboard/Charts'
import { ErrorState, Skeleton } from '../components/common/States'
import { PageHeader, StatCard } from '../components/common/Misc'
import { TicketTable } from '../components/tickets/TicketTable'
import { useAuth } from '../context/AuthContext'
import { useAsync } from '../hooks/useAsync'
import { dashboardService } from '../services/misc'
import type { Ticket } from '../types'

function TicketSection({ title, subtitle, state, tone, emptyTitle }: {
  title: string
  subtitle?: string
  state: { data: Ticket[] | null; loading: boolean; error: string | null; reload: () => void }
  tone?: 'danger'
  emptyTitle: string
}) {
  return (
    <section className={`card overflow-hidden ${tone === 'danger' ? 'border-red-200' : ''}`} aria-label={title}>
      <div className={`border-b px-4 py-3 ${tone === 'danger' ? 'border-red-100 bg-red-50' : 'border-slate-200'}`}>
        <h2 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
          {tone === 'danger' && <AlertTriangle className="h-4 w-4 text-red-600" aria-hidden />} {title}
        </h2>
        {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
      </div>
      {state.error ? <ErrorState message={state.error} onRetry={state.reload} /> : <TicketTable compact tickets={state.data ?? []} loading={state.loading && !state.data} emptyTitle={emptyTitle} />}
    </section>
  )
}

export default function DashboardPage() {
  const { hasRole, user } = useAuth()
  const navigate = useNavigate()
  const stats = useAsync(() => dashboardService.stats(), [])
  const prio = useAsync(() => dashboardService.priority(), [])
  const status = useAsync(() => dashboardService.status(), [])
  const category = useAsync(() => dashboardService.category(), [])
  const recent = useAsync(() => dashboardService.recent(), [])
  const updated = useAsync(() => dashboardService.updated(), [])
  const attention = useAsync(() => dashboardService.attention(), [])
  const overdue = useAsync(() => dashboardService.overdue(), [])
  const privileged = hasRole('manager', 'admin')
  const workload = useAsync(() => (privileged ? dashboardService.workload() : Promise.resolve([])), [privileged])
  const go = (q: string) => () => navigate(`/tickets?${q}`)
  const s = stats.data

  const cards = s && [
    { label: 'Total requests', value: s.total, icon: <TicketIcon className="h-4 w-4" />, onClick: go('') },
    { label: 'New', value: s.new, tone: 'blue' as const, icon: <Inbox className="h-4 w-4" />, onClick: go('status=New') },
    { label: 'Critical (open)', value: s.critical, tone: 'red' as const, icon: <Flame className="h-4 w-4" />, onClick: go('priority=Critical') },
    { label: 'High priority (open)', value: s.high, tone: 'orange' as const, icon: <AlertTriangle className="h-4 w-4" />, onClick: go('priority=High') },
    { label: 'In progress', value: s.in_progress, tone: 'blue' as const, icon: <Loader className="h-4 w-4" />, onClick: go('status=In%20Progress') },
    { label: 'Unresolved', value: s.unresolved, tone: 'amber' as const, icon: <ListChecks className="h-4 w-4" /> },
    { label: 'Overdue', value: s.overdue, tone: 'red' as const, icon: <Clock className="h-4 w-4" />, onClick: go('overdue=true') },
    { label: 'Resolved', value: s.resolved, tone: 'green' as const, icon: <CheckCircle2 className="h-4 w-4" />, onClick: go('status=Resolved,Closed') },
  ]

  return (
    <>
      <PageHeader
        title="Dashboard"
        subtitle={user?.role === 'agent' ? 'Your assigned and unassigned requests' : 'Live overview of all support requests'}
      />

      {stats.error ? (
        <div className="card mb-6"><ErrorState message={stats.error} onRetry={stats.reload} /></div>
      ) : (
        <div className="mb-3 grid grid-cols-2 gap-3 md:grid-cols-4" aria-label="Key statistics">
          {cards
            ? cards.map((c) => <StatCard key={c.label} {...c} />)
            : Array.from({ length: 8 }).map((_, i) => <div key={i} className="card p-4"><Skeleton className="h-4 w-20" /><Skeleton className="mt-3 h-8 w-12" /></div>)}
        </div>
      )}
      {s && (
        <div className="mb-6 flex flex-wrap gap-x-6 gap-y-1 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm text-slate-600" aria-label="SLA watch">
          <span className="font-medium text-slate-800">SLA watch</span>
          <span className="inline-flex items-center gap-1"><Hourglass className="h-3.5 w-3.5 text-amber-600" aria-hidden /> {s.approaching_due} approaching due date</span>
          <button className="inline-flex items-center gap-1 hover:text-blue-700" onClick={go('assigned_employee_id=unassigned')}><UserX className="h-3.5 w-3.5 text-slate-500" aria-hidden /> {s.unassigned} unassigned</button>
          <span className="inline-flex items-center gap-1"><Clock className="h-3.5 w-3.5 text-slate-500" aria-hidden /> {s.long_running} unresolved for 7+ days</span>
        </div>
      )}

      <div className="mb-6 grid gap-4 lg:grid-cols-3">
        <DistributionChart title="Priority distribution" subtitle="All requests" data={prio.data} loading={prio.loading} error={prio.error} onRetry={prio.reload} colorFor={(n) => PRIORITY_COLORS[n]} labelWidth={64} onBarClick={(n) => navigate(`/tickets?priority=${n}`)} />
        <DistributionChart title="Status distribution" subtitle="All requests" data={status.data} loading={status.loading} error={status.error} onRetry={status.reload} labelWidth={130} onBarClick={(n) => navigate(`/tickets?status=${encodeURIComponent(n)}`)} />
        <DistributionChart title="Requests by category" subtitle="All requests" data={category.data} loading={category.loading} error={category.error} onRetry={category.reload} labelWidth={130} />
      </div>

      <div className="mb-6 space-y-6">
        <TicketSection title="Overdue requests" subtitle="Open requests past their SLA due date, oldest first" state={overdue} tone="danger" emptyTitle="No overdue requests" />
        <TicketSection title="Critical & high-priority requests needing attention" subtitle="Open requests, most urgent first" state={attention} emptyTitle="Nothing urgent right now" />
      </div>

      <div className="mb-6 grid gap-6 xl:grid-cols-2">
        <TicketSection title="Recent support requests" state={recent} emptyTitle="No requests yet" />
        <TicketSection title="Recently updated tickets" state={updated} emptyTitle="No recent updates" />
      </div>

      {privileged && (
        <section className="card overflow-hidden" aria-label="Employee workload">
          <div className="border-b border-slate-200 px-4 py-3"><h2 className="text-sm font-semibold text-slate-900">Employee workload</h2><p className="text-xs text-slate-500">Open tickets per active employee</p></div>
          {workload.error ? <ErrorState message={workload.error} onRetry={workload.reload} /> : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-100">
                <thead className="bg-slate-50"><tr><th className="th">Employee</th><th className="th">Role</th><th className="th text-right">Open</th><th className="th text-right">Overdue</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {(workload.data ?? []).map((w) => (
                    <tr key={w.employee_id}>
                      <td className="td font-medium">{w.name}</td><td className="td capitalize">{w.role}</td>
                      <td className="td text-right tabular-nums">{w.open}</td>
                      <td className={`td text-right tabular-nums ${w.overdue ? 'font-medium text-red-600' : ''}`}>{w.overdue}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </>
  )
}
