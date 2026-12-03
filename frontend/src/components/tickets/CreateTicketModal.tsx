import { Loader2, Sparkles } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Modal } from '../common/Modal'
import { Field } from '../common/Misc'
import { AIAnalysisCard } from './AIAnalysisCard'
import { useDebounce } from '../../hooks/useAsync'
import { errorMessage } from '../../services/api'
import { customerService } from '../../services/misc'
import { ticketService, type AnalysisPreview, type CreateTicketInput } from '../../services/tickets'
import { PRIORITIES, type Customer, type Priority, type Ticket } from '../../types'

interface Props {
  open: boolean
  onClose: () => void
  onCreated: (t: Ticket) => void
  defaultCustomer?: Customer
}

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

export function CreateTicketModal({ open, onClose, onCreated, defaultCustomer }: Props) {
  const [mode, setMode] = useState<'existing' | 'new'>('existing')
  const [query, setQuery] = useState('')
  const debounced = useDebounce(query, 300)
  const [matches, setMatches] = useState<Customer[]>([])
  const [customer, setCustomer] = useState<Customer | null>(defaultCustomer ?? null)
  const [nc, setNc] = useState({ name: '', email: '', phone: '' })
  const [subject, setSubject] = useState('')
  const [description, setDescription] = useState('')
  const [manual, setManual] = useState<'' | Priority>('')
  const [reason, setReason] = useState('')
  const [preview, setPreview] = useState<AnalysisPreview | null>(null)
  const [analysing, setAnalysing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open || mode !== 'existing' || debounced.trim().length < 1) {
      setMatches([])
      return
    }
    let live = true
    customerService.list({ q: debounced.trim(), per_page: 5 }).then((r) => live && setMatches(r.items)).catch(() => live && setMatches([]))
    return () => {
      live = false
    }
  }, [debounced, mode, open])

  const analyse = async () => {
    setError(null)
    if (description.trim().length < 10) {
      setError('Write the complaint description (at least 10 characters) before analysing.')
      return
    }
    setAnalysing(true)
    try {
      setPreview(await ticketService.analyse(subject, description))
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setAnalysing(false)
    }
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    if (mode === 'existing' && !customer) return setError('Select a customer.')
    if (mode === 'new' && (!nc.name.trim() || !EMAIL_RE.test(nc.email.trim()))) return setError('Enter the new customer’s name and a valid email.')
    if (subject.trim().length < 3) return setError('Subject must be at least 3 characters.')
    if (description.trim().length < 10) return setError('Description must be at least 10 characters.')

    const body: CreateTicketInput = { subject: subject.trim(), description: description.trim() }
    if (mode === 'existing' && customer) body.customer_id = customer.id
    else body.new_customer = { name: nc.name.trim(), email: nc.email.trim(), phone: nc.phone.trim() || undefined }
    if (manual) {
      body.priority = manual
      if (reason.trim()) body.override_reason = reason.trim()
    }
    setBusy(true)
    try {
      onCreated(await ticketService.create(body))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open={open}
      title="New support request"
      onClose={onClose}
      wide
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={onClose}>Cancel</button>
          <button type="submit" form="create-ticket-form" className="btn-primary" disabled={busy}>
            {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} Create request
          </button>
        </>
      }
    >
      <form id="create-ticket-form" onSubmit={submit} noValidate className="space-y-4">
        {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}

        <fieldset>
          <legend className="label">Customer</legend>
          <div className="mb-2 flex gap-4 text-sm">
            <label className="flex items-center gap-1.5"><input type="radio" checked={mode === 'existing'} onChange={() => setMode('existing')} /> Existing</label>
            <label className="flex items-center gap-1.5"><input type="radio" checked={mode === 'new'} onChange={() => setMode('new')} /> New customer</label>
          </div>
          {mode === 'existing' ? (
            customer ? (
              <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm">
                <span>#{customer.id} · {customer.name} <span className="text-slate-500">({customer.email})</span></span>
                <button type="button" className="text-blue-700 hover:underline" onClick={() => setCustomer(null)}>Change</button>
              </div>
            ) : (
              <div>
                <input aria-label="Search customers" className="input" placeholder="Search customers by name, email or ID" value={query} onChange={(e) => setQuery(e.target.value)} />
                {matches.length > 0 && (
                  <ul className="mt-1 divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white text-sm shadow-sm">
                    {matches.map((c) => (
                      <li key={c.id}>
                        <button type="button" className="w-full px-3 py-2 text-left hover:bg-slate-50" onClick={() => setCustomer(c)}>
                          #{c.id} · {c.name} <span className="text-slate-500">({c.email})</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )
          ) : (
            <div className="grid gap-2 sm:grid-cols-3">
              <input aria-label="Customer name" className="input" placeholder="Name" value={nc.name} onChange={(e) => setNc({ ...nc, name: e.target.value })} />
              <input aria-label="Customer email" className="input" placeholder="Email" value={nc.email} onChange={(e) => setNc({ ...nc, email: e.target.value })} />
              <input aria-label="Customer phone" className="input" placeholder="Phone (optional)" value={nc.phone} onChange={(e) => setNc({ ...nc, phone: e.target.value })} />
            </div>
          )}
        </fieldset>

        <Field label="Subject">
          <input className="input" value={subject} maxLength={255} onChange={(e) => setSubject(e.target.value)} />
        </Field>
        <Field label="Complaint description">
          <textarea className="input min-h-28" value={description} onChange={(e) => { setDescription(e.target.value); setPreview(null) }} />
        </Field>

        <div className="flex flex-wrap items-center gap-3">
          <button type="button" className="btn-secondary" onClick={analyse} disabled={analysing}>
            {analysing ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Sparkles className="h-4 w-4 text-blue-600" aria-hidden />}
            Preview AI analysis
          </button>
          <span className="text-xs text-slate-500">Optional. The same analysis runs automatically on creation.</span>
        </div>
        {preview && <AIAnalysisCard analysis={preview} title="AI analysis preview" />}

        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Priority" hint="Leave on AI recommendation unless you need to set it manually.">
            <select className="input" value={manual} onChange={(e) => setManual(e.target.value as '' | Priority)}>
              <option value="">Use AI recommendation</option>
              {PRIORITIES.map((p) => <option key={p}>{p}</option>)}
            </select>
          </Field>
          {manual && (
            <Field label="Reason for manual priority (optional)">
              <input className="input" value={reason} onChange={(e) => setReason(e.target.value)} />
            </Field>
          )}
        </div>
      </form>
    </Modal>
  )
}
