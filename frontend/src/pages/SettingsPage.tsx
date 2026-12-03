import { useEffect, useState } from 'react'
import { PriorityBadge } from '../components/common/Badges'
import { PageHeader } from '../components/common/Misc'
import { ErrorState, TableSkeleton } from '../components/common/States'
import { useToast } from '../context/ToastContext'
import { useAsync } from '../hooks/useAsync'
import { errorMessage } from '../services/api'
import { adminService } from '../services/misc'
import type { SLARule } from '../types'

function SlaRow({ rule, onSaved }: { rule: SLARule; onSaved: () => void }) {
  const toast = useToast()
  const [resolve, setResolve] = useState(String(rule.resolve_hours))
  const [warn, setWarn] = useState(String(rule.warn_hours))
  const [recalc, setRecalc] = useState(false)
  const [busy, setBusy] = useState(false)
  useEffect(() => { setResolve(String(rule.resolve_hours)); setWarn(String(rule.warn_hours)) }, [rule])
  const dirty = Number(resolve) !== rule.resolve_hours || Number(warn) !== rule.warn_hours

  const save = async () => {
    const r = Number(resolve), w = Number(warn)
    if (!Number.isInteger(r) || r < 1 || !Number.isInteger(w) || w < 0) return toast.error('Enter whole numbers (resolve ≥ 1h, warning ≥ 0h).')
    setBusy(true)
    try {
      const res = await adminService.updateSla(rule.priority, { resolve_hours: r, warn_hours: w }, recalc)
      toast.success(`${rule.priority} SLA saved${recalc ? ` · ${res.recalculated} open tickets recalculated` : ''}`)
      onSaved()
    } catch (e) {
      toast.error(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <tr>
      <td className="td"><PriorityBadge priority={rule.priority} /></td>
      <td className="td"><input aria-label={`${rule.priority} resolve hours`} className="input w-24" inputMode="numeric" value={resolve} onChange={(e) => setResolve(e.target.value)} /></td>
      <td className="td"><input aria-label={`${rule.priority} warning hours`} className="input w-24" inputMode="numeric" value={warn} onChange={(e) => setWarn(e.target.value)} /></td>
      <td className="td"><label className="flex items-center gap-1.5 text-xs"><input type="checkbox" checked={recalc} onChange={(e) => setRecalc(e.target.checked)} /> Apply to open tickets</label></td>
      <td className="td text-right"><button className="btn-primary px-3 py-1.5 text-xs" disabled={!dirty || busy} onClick={save}>Save</button></td>
    </tr>
  )
}

export default function SettingsPage() {
  const rules = useAsync(() => adminService.slaRules(), [])
  const settings = useAsync(() => adminService.settings(), [])
  const order = ['Critical', 'High', 'Medium', 'Low']
  const sorted = [...(rules.data ?? [])].sort((a, b) => order.indexOf(a.priority) - order.indexOf(b.priority))

  return (
    <>
      <PageHeader title="SLA & Settings" subtitle="Priority-based SLA targets and application configuration" />
      <section className="card mb-6 overflow-hidden" aria-label="SLA rules">
        <div className="border-b border-slate-200 px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-900">SLA rules</h2>
          <p className="text-xs text-slate-500">New tickets (and priority changes) get a due date of creation time + resolve hours. “Warning” is the window before the due date counted as approaching.</p>
        </div>
        {rules.error ? <ErrorState message={rules.error} onRetry={rules.reload} /> : rules.loading && !rules.data ? <TableSkeleton cols={5} rows={4} /> : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100">
              <thead className="bg-slate-50"><tr><th className="th">Priority</th><th className="th">Resolve within (h)</th><th className="th">Warn before (h)</th><th className="th">Existing tickets</th><th className="th" /></tr></thead>
              <tbody className="divide-y divide-slate-100">{sorted.map((r) => <SlaRow key={r.id} rule={r} onSaved={rules.reload} />)}</tbody>
            </table>
          </div>
        )}
      </section>
      <section className="card p-4" aria-label="Application settings">
        <h2 className="mb-2 text-sm font-semibold text-slate-900">Application settings (read-only)</h2>
        <p className="mb-3 text-xs text-slate-500">Configured through environment variables on the server. Secrets are never shown.</p>
        {settings.error ? <ErrorState message={settings.error} onRetry={settings.reload} /> : (
          <dl className="grid gap-2 text-sm sm:grid-cols-2">
            {Object.entries(settings.data ?? {}).filter(([, v]) => typeof v !== 'object').map(([k, v]) => (
              <div key={k} className="flex justify-between rounded-lg bg-slate-50 px-3 py-2"><dt className="text-slate-500">{k.replace(/_/g, ' ')}</dt><dd className="font-medium text-slate-900">{String(v)}</dd></div>
            ))}
          </dl>
        )}
      </section>
    </>
  )
}
