import { Pencil, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { Modal } from '../components/common/Modal'
import { Field, PageHeader } from '../components/common/Misc'
import { ErrorState, TableSkeleton } from '../components/common/States'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { useAsync } from '../hooks/useAsync'
import { errorMessage } from '../services/api'
import { adminService } from '../services/misc'
import type { Role, User } from '../types'

const ROLES: Role[] = ['agent', 'manager', 'admin']

export default function UsersPage() {
  const { hasRole, user: me } = useAuth()
  const toast = useToast()
  const isAdmin = hasRole('admin')
  const emps = useAsync(() => adminService.employees(), [])
  const depts = useAsync(() => adminService.departments(), [])
  const [editing, setEditing] = useState<User | 'new' | null>(null)

  return (
    <>
      <PageHeader
        title="Team"
        subtitle={isAdmin ? 'Manage employees, roles and access' : 'Active employees'}
        actions={isAdmin && <button className="btn-primary" onClick={() => setEditing('new')}><UserPlus className="h-4 w-4" aria-hidden /> Add employee</button>}
      />
      <div className="card overflow-hidden">
        {emps.error ? <ErrorState message={emps.error} onRetry={emps.reload} /> : emps.loading && !emps.data ? <TableSkeleton cols={5} /> : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200">
              <thead className="bg-slate-50"><tr>
                <th className="th">Name</th>{isAdmin && <th className="th">Email</th>}<th className="th">Role</th><th className="th">Department</th><th className="th">Status</th>{isAdmin && <th className="th text-right">Actions</th>}
              </tr></thead>
              <tbody className="divide-y divide-slate-100">
                {emps.data?.map((e) => (
                  <tr key={e.id}>
                    <td className="td font-medium">{e.name}{e.id === me?.id && <span className="ml-2 text-xs text-slate-400">(you)</span>}</td>
                    {isAdmin && <td className="td">{e.email}</td>}
                    <td className="td capitalize">{e.role}</td>
                    <td className="td">{e.department ?? '—'}</td>
                    <td className="td"><span className={`rounded-full px-2 py-0.5 text-xs font-medium ${e.is_active ? 'bg-green-50 text-green-700' : 'bg-slate-100 text-slate-500'}`}>{e.is_active ? 'Active' : 'Inactive'}</span></td>
                    {isAdmin && <td className="td text-right"><button className="btn-secondary px-2 py-1 text-xs" onClick={() => setEditing(e)}><Pencil className="h-3.5 w-3.5" aria-hidden /> Edit</button></td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {editing && (
        <EmployeeModal
          key={editing === 'new' ? 'new' : editing.id}
          target={editing}
          departments={depts.data ?? []}
          selfId={me?.id}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); emps.reload(); toast.success('Employee saved') }}
        />
      )}
    </>
  )
}

function EmployeeModal({ target, departments, selfId, onClose, onSaved }: { target: User | 'new'; departments: { id: number; name: string }[]; selfId?: number; onClose: () => void; onSaved: () => void }) {
  const isNew = target === 'new'
  const t = isNew ? null : target
  const [name, setName] = useState(t?.name ?? '')
  const [email, setEmail] = useState(t?.email ?? '')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<Role>(t?.role ?? 'agent')
  const [dept, setDept] = useState<string>(t?.department_id ? String(t.department_id) : '')
  const [active, setActive] = useState(t?.is_active ?? true)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const self = t?.id === selfId

  const save = async () => {
    setErr(null)
    if (!name.trim() || !email.trim()) return setErr('Name and email are required.')
    if (isNew && password.length < 8) return setErr('Password must be at least 8 characters.')
    if (!isNew && password && password.length < 8) return setErr('New password must be at least 8 characters.')
    setBusy(true)
    try {
      const base = { name: name.trim(), email: email.trim(), role, department_id: dept ? Number(dept) : null }
      if (isNew) await adminService.createEmployee({ ...base, password })
      else await adminService.updateEmployee(t!.id, { ...base, is_active: active, ...(password ? { password } : {}) })
      onSaved()
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open title={isNew ? 'Add employee' : `Edit ${t!.name}`} onClose={onClose} footer={<><button className="btn-secondary" onClick={onClose}>Cancel</button><button className="btn-primary" disabled={busy} onClick={save}>Save</button></>}>
      <div className="space-y-3">
        {err && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{err}</div>}
        <Field label="Full name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Email"><input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field label={isNew ? 'Password' : 'Reset password (optional)'} hint="At least 8 characters. Stored as a salted hash.">
          <input className="input" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Role"><select className="input" value={role} disabled={self} onChange={(e) => setRole(e.target.value as Role)}>{ROLES.map((r) => <option key={r} value={r}>{r}</option>)}</select></Field>
          <Field label="Department"><select className="input" value={dept} onChange={(e) => setDept(e.target.value)}><option value="">None</option>{departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>
        </div>
        {!isNew && (
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={active} disabled={self} onChange={(e) => setActive(e.target.checked)} /> Account active</label>
        )}
        {self && <p className="text-xs text-slate-500">You cannot change your own role or deactivate your own account.</p>}
      </div>
    </Modal>
  )
}
