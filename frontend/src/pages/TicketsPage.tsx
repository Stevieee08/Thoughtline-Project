import { Plus } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { ErrorState } from '../components/common/States'
import { PageHeader, Pagination, pagerProps } from '../components/common/Misc'
import { CreateTicketModal } from '../components/tickets/CreateTicketModal'
import { TicketFilters } from '../components/tickets/TicketFilters'
import { TicketTable } from '../components/tickets/TicketTable'
import { useToast } from '../context/ToastContext'
import { useAsync, useDebounce } from '../hooks/useAsync'
import { adminService } from '../services/misc'
import { ticketService } from '../services/tickets'
import type { Ticket, TicketFilters as Filters } from '../types'

const PER_PAGE = 15
const DEFAULTS: Filters = { sort_by: 'created_at', order: 'desc', page: 1, per_page: PER_PAGE }

export default function TicketsPage() {
  const toast = useToast()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [filters, setFilters] = useState<Filters>(() => ({
    ...DEFAULTS,
    priority: params.get('priority') ?? undefined,
    status: params.get('status') ?? undefined,
    overdue: params.get('overdue') === 'true' || undefined,
    assigned_employee_id: params.get('assigned_employee_id') ?? undefined,
  }))
  const [creating, setCreating] = useState(false)
  const debouncedQ = useDebounce(filters.q, 350)

  const { data: employees } = useAsync(() => adminService.employees(), [])
  const { data, loading, error, reload } = useAsync(
    () => ticketService.list({ ...filters, q: debouncedQ }),
    [debouncedQ, filters.priority, filters.status, filters.category, filters.assigned_employee_id, filters.overdue, filters.sort_by, filters.order, filters.page],
  )

  // re-sync if the URL query changes (e.g. dashboard shortcut while already on the page)
  useEffect(() => {
    setFilters((f) => ({
      ...f,
      priority: params.get('priority') ?? f.priority,
      status: params.get('status') ?? f.status,
      overdue: params.get('overdue') === 'true' ? true : f.overdue,
    }))
  }, [params])

  const change = useCallback((patch: Partial<Filters>) => setFilters((f) => ({ ...f, ...patch, page: 'page' in patch ? patch.page : 1 })), [])

  const onCreated = (t: Ticket) => {
    setCreating(false)
    if (t.ai_status === 'rules_only') toast.error('AI analysis unavailable: a rule-based priority was applied. Please review it.')
    else toast.success(`Request #${t.id} created`)
    navigate(`/tickets/${t.id}`)
  }

  return (
    <>
      <PageHeader
        title="Support Requests"
        subtitle="Search, filter and manage customer tickets"
        actions={<button className="btn-primary" onClick={() => setCreating(true)}><Plus className="h-4 w-4" aria-hidden /> New request</button>}
      />
      <div className="card overflow-hidden">
        <TicketFilters value={filters} employees={employees ?? []} onChange={change} onReset={() => setFilters(DEFAULTS)} />
        {error ? (
          <ErrorState message={error} onRetry={reload} />
        ) : (
          <>
            <TicketTable tickets={data?.items ?? []} loading={loading && !data} />
            {data && <Pagination {...pagerProps(data)} onPage={(p) => change({ page: p })} />}
          </>
        )}
      </div>
      <CreateTicketModal open={creating} onClose={() => setCreating(false)} onCreated={onCreated} />
    </>
  )
}
