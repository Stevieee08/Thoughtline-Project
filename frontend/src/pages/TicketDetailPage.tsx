import { ArrowLeft, Flame, Pencil } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { PriorityBadge, StatusBadge } from '../components/common/Badges'
import { ConfirmDialog, Modal } from '../components/common/Modal'
import { Field } from '../components/common/Misc'
import { ErrorState, Skeleton } from '../components/common/States'
import { AIAnalysisCard } from '../components/tickets/AIAnalysisCard'
import { HistoryTimeline } from '../components/tickets/HistoryTimeline'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { useAsync } from '../hooks/useAsync'
import { errorMessage } from '../services/api'
import { adminService } from '../services/misc'
import { ticketService } from '../services/tickets'
import { CATEGORIES, PRIORITIES, STATUSES, type Category, type Priority, type Status, type Ticket } from '../types'
import { fmtDateTime, relativeDue } from '../utils/format'

export default function TicketDetailPage() {
  const id = Number(useParams().id)
  const { user, hasRole } = useAuth()
  const toast = useToast()
  const ticketQ = useAsync(() => ticketService.get(id), [id])
  const histQ = useAsync(() => ticketService.history(id), [id])
  const empQ = useAsync(() => adminService.employees(), [])

  const [status, setStatus] = useState<Status | ''>('')
  const [statusComment, setStatusComment] = useState('')
  const [priority, setPriority] = useState<Priority | ''>('')
  const [reason, setReason] = useState('')
  const [assignee, setAssignee] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [confirmEscalate, setConfirmEscalate] = useState(false)
  const [editing, setEditing] = useState(false)

  const t = ticketQ.data
  if (ticketQ.loading && !t) {
    return <div role="status" aria-label="Loading ticket" className="space-y-4"><Skeleton className="h-8 w-1/2" /><Skeleton className="h-40" /><Skeleton className="h-60" /></div>
  }
  if (ticketQ.error || !t) {
    return <ErrorState message={ticketQ.error ?? 'Ticket not found'} onRetry={ticketQ.reload} />
  }

  const privileged = hasRole('manager', 'admin')
  const canModify = privileged || t.assigned_employee_id === user?.id
  const employees = empQ.data ?? []
  const nameOf = (eid: number | null) => employees.find((e) => e.id === eid)?.name ?? `employee #${eid}`
  const closed = t.status === 'Resolved' || t.status === 'Closed'
  const ai = t.ai_analysis

  const run = async (key: string, fn: () => Promise<unknown>, ok: string, reset?: () => void) => {
    setBusy(key)
    try {
      await fn()
      toast.success(ok)
      reset?.()
      ticketQ.reload()
      histQ.reload()
    } catch (e) {
      toast.error(errorMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const row = (label: string, value: React.ReactNode) => (
    <div className="flex justify-between gap-3 py-2 text-sm"><dt className="text-slate-500">{label}</dt><dd className="text-right text-slate-900">{value}</dd></div>
  )

  return (
    <>
      <Link to="/tickets" className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Back to requests
      </Link>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-mono text-xs text-slate-500">Ticket #{t.id}</p>
          <h1 className="text-xl font-semibold text-slate-900">{t.subject}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <PriorityBadge priority={t.priority} />
            <StatusBadge status={t.status} />
            {t.is_overdue && <span className="rounded-full bg-red-600 px-2 py-0.5 text-xs font-medium text-white">Overdue</span>}
            {t.escalated && <span className="inline-flex items-center gap-1 text-xs font-medium text-red-600"><Flame className="h-3.5 w-3.5" aria-hidden />Escalated</span>}
          </div>
        </div>
        {canModify && <button className="btn-secondary" onClick={() => setEditing(true)}><Pencil className="h-4 w-4" aria-hidden /> Edit details</button>}
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <section className="card p-4">
            <h2 className="mb-2 text-sm font-semibold text-slate-900">Complaint</h2>
            <p className="whitespace-pre-wrap text-sm text-slate-700">{t.description}</p>
          </section>

          {ai ? (
            <AIAnalysisCard analysis={{ ...ai, category: ai.recommended_category }} approvedPriority={t.priority} />
          ) : (
            <section className="card p-4 text-sm text-slate-500">No AI analysis is stored for this ticket.</section>
          )}

          <section className="card p-4">
            <h2 className="mb-3 text-sm font-semibold text-slate-900">Activity history</h2>
            {histQ.loading && !histQ.data ? <Skeleton className="h-24" /> : histQ.error ? <ErrorState message={histQ.error} onRetry={histQ.reload} /> : (
              <HistoryTimeline items={histQ.data ?? []} nameOf={nameOf} />
            )}
            <form
              className="mt-4 border-t border-slate-100 pt-4"
              onSubmit={(e) => {
                e.preventDefault()
                if (note.trim()) run('note', () => ticketService.comment(id, note.trim()), 'Note added', () => setNote(''))
              }}
            >
              <Field label="Add internal note">
                <textarea className="input min-h-20" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Visible to employees only" />
              </Field>
              <button className="btn-primary mt-2" disabled={!note.trim() || busy === 'note'}>Add note</button>
            </form>
          </section>
        </div>

        <div className="space-y-5">
          <section className="card p-4">
            <h2 className="mb-1 text-sm font-semibold text-slate-900">Details</h2>
            <dl className="divide-y divide-slate-100">
              {row('Customer', <Link className="text-blue-700 hover:underline" to={`/customers/${t.customer_id}`}>#{t.customer_id} {t.customer_name}</Link>)}
              {row('Email', t.customer?.email ?? '—')}
              {row('Category', t.category)}
              {row('Assigned to', t.assigned_employee_name ?? <span className="text-slate-400">Unassigned</span>)}
              {row('Created', fmtDateTime(t.created_at))}
              {row('Last updated', fmtDateTime(t.updated_at))}
              {row('SLA due', <span className={t.is_overdue ? 'font-medium text-red-600' : ''}>{fmtDateTime(t.due_at)}{!closed && <span className="block text-xs">{relativeDue(t.due_at, t.is_overdue)}</span>}</span>)}
              {row('Resolved', fmtDateTime(t.resolved_at))}
            </dl>
          </section>

          <section className="card space-y-4 p-4" aria-label="Ticket actions">
            <h2 className="text-sm font-semibold text-slate-900">Actions</h2>

            <div>
              <Field label="Update status">
                <select aria-label="New status" className="input" value={status} disabled={!canModify} onChange={(e) => setStatus(e.target.value as Status)}>
                  <option value="">Select status…</option>
                  {STATUSES.filter((s) => s !== t.status).map((s) => <option key={s}>{s}</option>)}
                </select>
              </Field>
              <input aria-label="Status comment" className="input mt-2" placeholder="Comment (optional)" value={statusComment} disabled={!canModify} onChange={(e) => setStatusComment(e.target.value)} />
              <button className="btn-primary mt-2 w-full" disabled={!canModify || !status || busy === 'status'}
                onClick={() => run('status', () => ticketService.setStatus(id, status as Status, statusComment || undefined), 'Status updated', () => { setStatus(''); setStatusComment('') })}>
                Update status
              </button>
              {!canModify && <p className="mt-1 text-xs text-slate-500">Only the assignee or a manager can change this ticket. Claim it first.</p>}
            </div>

            <div className="border-t border-slate-100 pt-4">
              {privileged ? (
                <>
                  <Field label="Assign to">
                    <select aria-label="Assign to" className="input" value={assignee} onChange={(e) => setAssignee(e.target.value)}>
                      <option value="">Select employee…</option>
                      <option value="none">Unassigned</option>
                      {employees.map((e) => <option key={e.id} value={e.id}>{e.name} ({e.role})</option>)}
                    </select>
                  </Field>
                  <button className="btn-primary mt-2 w-full" disabled={!assignee || busy === 'assign'}
                    onClick={() => run('assign', () => ticketService.assign(id, assignee === 'none' ? null : Number(assignee)), 'Assignment updated', () => setAssignee(''))}>
                    Assign
                  </button>
                </>
              ) : (
                !t.assigned_employee_id && (
                  <button className="btn-primary w-full" disabled={busy === 'assign'} onClick={() => run('assign', () => ticketService.assign(id, user!.id), 'Ticket assigned to you')}>
                    Assign to me
                  </button>
                )
              )}
            </div>

            {privileged && (
              <div className="border-t border-slate-100 pt-4">
                <Field label="Approved priority" hint={ai && priority && priority !== ai.recommended_priority ? `Overrides AI recommendation (${ai.recommended_priority}); please give a reason.` : undefined}>
                  <select aria-label="Approved priority" className="input" value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
                    <option value="">Select priority…</option>
                    {PRIORITIES.filter((p) => p !== t.priority).map((p) => <option key={p}>{p}</option>)}
                  </select>
                </Field>
                <input aria-label="Priority change reason" className="input mt-2" placeholder="Reason (recommended when overriding AI)" value={reason} onChange={(e) => setReason(e.target.value)} />
                <button className="btn-primary mt-2 w-full" disabled={!priority || busy === 'priority'}
                  onClick={() => run('priority', () => ticketService.setPriority(id, priority as Priority, reason || undefined), 'Priority updated', () => { setPriority(''); setReason('') })}>
                  Update priority
                </button>
                {!t.escalated && (
                  <button className="btn-secondary mt-2 w-full" onClick={() => setConfirmEscalate(true)}><Flame className="h-4 w-4 text-red-600" aria-hidden /> Escalate</button>
                )}
              </div>
            )}
          </section>
        </div>
      </div>

      <ConfirmDialog
        open={confirmEscalate}
        title="Escalate this request?"
        message="The priority will be raised to Critical, the SLA due date recalculated, and the escalation recorded in the history."
        confirmLabel="Escalate"
        danger
        busy={busy === 'escalate'}
        onCancel={() => setConfirmEscalate(false)}
        onConfirm={() => run('escalate', () => ticketService.escalate(id, 'Escalated from ticket page'), 'Request escalated', () => setConfirmEscalate(false))}
      />
      <EditModal key={t.updated_at} open={editing} ticket={t} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); ticketQ.reload(); histQ.reload(); toast.success('Details saved') }} />
    </>
  )
}

function EditModal({ open, ticket, onClose, onSaved }: { open: boolean; ticket: Ticket; onClose: () => void; onSaved: () => void }) {
  const [subject, setSubject] = useState(ticket.subject)
  const [description, setDescription] = useState(ticket.description ?? '')
  const [category, setCategory] = useState<Category>(ticket.category)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const save = async () => {
    setBusy(true)
    setErr(null)
    try {
      await ticketService.update(ticket.id, { subject, description, category })
      onSaved()
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal open={open} onClose={onClose} title="Edit ticket details" footer={<><button className="btn-secondary" onClick={onClose}>Cancel</button><button className="btn-primary" disabled={busy} onClick={save}>Save</button></>}>
      <div className="space-y-3">
        {err && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{err}</div>}
        <Field label="Subject"><input className="input" value={subject} onChange={(e) => setSubject(e.target.value)} /></Field>
        <Field label="Category">
          <select className="input" value={category} onChange={(e) => setCategory(e.target.value as Category)}>{CATEGORIES.map((c) => <option key={c}>{c}</option>)}</select>
        </Field>
        <Field label="Description"><textarea className="input min-h-28" value={description} onChange={(e) => setDescription(e.target.value)} /></Field>
        <p className="text-xs text-slate-500">Priority, status and assignment are changed from the Actions panel so they are audited separately.</p>
      </div>
    </Modal>
  )
}
