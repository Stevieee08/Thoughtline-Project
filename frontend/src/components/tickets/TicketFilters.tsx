import { Search, X } from 'lucide-react'
import { CATEGORIES, PRIORITIES, STATUSES, type TicketFilters as Filters, type User } from '../../types'

interface Props {
  value: Filters
  employees: User[]
  onChange: (patch: Partial<Filters>) => void
  onReset: () => void
}

export function TicketFilters({ value, employees, onChange, onReset }: Props) {
  const sel = 'input py-1.5'
  return (
    <div className="space-y-3 border-b border-slate-200 p-4" role="search">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-56 flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" aria-hidden />
          <input
            aria-label="Search tickets"
            className="input pl-9"
            placeholder="Search by subject, customer, description or #ID"
            value={value.q ?? ''}
            onChange={(e) => onChange({ q: e.target.value })}
          />
        </div>
        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" className="h-4 w-4 rounded border-slate-300" checked={!!value.overdue} onChange={(e) => onChange({ overdue: e.target.checked })} />
          Overdue only
        </label>
        <button className="btn-secondary" onClick={onReset}><X className="h-4 w-4" aria-hidden /> Reset</button>
      </div>
      <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
        <select aria-label="Filter by priority" className={sel} value={value.priority ?? ''} onChange={(e) => onChange({ priority: e.target.value })}>
          <option value="">All priorities</option>
          {PRIORITIES.map((p) => <option key={p}>{p}</option>)}
        </select>
        <select aria-label="Filter by status" className={sel} value={value.status ?? ''} onChange={(e) => onChange({ status: e.target.value })}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => <option key={s}>{s}</option>)}
        </select>
        <select aria-label="Filter by category" className={sel} value={value.category ?? ''} onChange={(e) => onChange({ category: e.target.value })}>
          <option value="">All categories</option>
          {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
        </select>
        <select aria-label="Filter by assignee" className={sel} value={value.assigned_employee_id ?? ''} onChange={(e) => onChange({ assigned_employee_id: e.target.value })}>
          <option value="">Any assignee</option>
          <option value="unassigned">Unassigned</option>
          {employees.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
        </select>
        <select
          aria-label="Sort tickets"
          className={sel}
          value={`${value.sort_by ?? 'created_at'}:${value.order ?? 'desc'}`}
          onChange={(e) => {
            const [sort_by, order] = e.target.value.split(':')
            onChange({ sort_by, order: order as 'asc' | 'desc' })
          }}
        >
          <option value="created_at:desc">Newest first</option>
          <option value="created_at:asc">Oldest first</option>
          <option value="priority:desc">Priority: high → low</option>
          <option value="priority:asc">Priority: low → high</option>
          <option value="due_at:asc">SLA due soonest</option>
        </select>
      </div>
    </div>
  )
}
