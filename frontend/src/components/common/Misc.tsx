import { ChevronLeft, ChevronRight } from 'lucide-react'
import type { ReactNode } from 'react'
import type { Paginated } from '../../types'

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
        {subtitle && <p className="mt-0.5 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Pagination({ page, pages, total, perPage, onPage }: { page: number; pages: number; total: number; perPage: number; onPage: (p: number) => void }) {
  const from = total === 0 ? 0 : (page - 1) * perPage + 1
  const to = Math.min(page * perPage, total)
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 px-4 py-3 text-sm text-slate-600">
      <span>
        {from}–{to} of {total}
      </span>
      <div className="flex items-center gap-1">
        <button className="btn-secondary px-2" aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          <ChevronLeft className="h-4 w-4" />
        </button>
        <span className="px-2">
          Page {page} of {pages}
        </span>
        <button className="btn-secondary px-2" aria-label="Next page" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  )
}

export const pagerProps = <T,>(d: Paginated<T>) => ({ page: d.page, pages: d.pages, total: d.total, perPage: d.per_page })

export function Field({ label, children, hint, error }: { label: string; children: ReactNode; hint?: string; error?: string }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      {children}
      {hint && !error && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
      {error && <span role="alert" className="mt-1 block text-xs text-red-600">{error}</span>}
    </label>
  )
}

export function StatCard({ label, value, tone = 'slate', icon, onClick }: {
  label: string
  value: number | string
  tone?: 'slate' | 'red' | 'orange' | 'blue' | 'green' | 'amber'
  icon?: ReactNode
  onClick?: () => void
}) {
  const tones = {
    slate: 'text-slate-900', red: 'text-red-600', orange: 'text-orange-600',
    blue: 'text-blue-600', green: 'text-emerald-600', amber: 'text-amber-600',
  }
  const body = (
    <>
      <div className="flex items-center justify-between text-slate-500">
        <span className="text-sm">{label}</span>
        {icon}
      </div>
      <div className={`mt-2 text-3xl font-semibold ${tones[tone]}`}>{value}</div>
    </>
  )
  const cls = 'card block p-4 text-left transition-shadow hover:shadow-md'
  if (onClick) return <button className={`${cls} w-full`} onClick={onClick}>{body}</button>
  return <div className={cls}>{body}</div>
}
