import { Info, Sparkles } from 'lucide-react'
import { PriorityBadge } from '../common/Badges'
import type { AIAnalysis, Category, Priority } from '../../types'

type Shape = Pick<AIAnalysis, 'severity' | 'business_impact' | 'time_sensitivity' | 'reasoning' | 'suggested_action' | 'rules_triggered' | 'source'> & {
  recommended_priority: Priority
  category: Category
}

export function AIAnalysisCard({ analysis, approvedPriority, title = 'AI recommendation' }: { analysis: Shape; approvedPriority?: Priority; title?: string }) {
  const overridden = approvedPriority && approvedPriority !== analysis.recommended_priority
  return (
    <section className="card p-4" aria-label={title}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
          <Sparkles className="h-4 w-4 text-blue-600" aria-hidden /> {title}
        </h3>
        <span className="text-xs text-slate-500">
          {analysis.source === 'rules_only' ? 'Rule-based (AI unavailable)' : 'AI + business rules'} · advisory only
        </span>
      </div>
      <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <div>
          <dt className="text-xs text-slate-500">Recommended priority</dt>
          <dd className="mt-1"><PriorityBadge priority={analysis.recommended_priority} /></dd>
        </div>
        <div><dt className="text-xs text-slate-500">Category</dt><dd className="mt-1">{analysis.category}</dd></div>
        <div><dt className="text-xs text-slate-500">Severity</dt><dd className="mt-1">{analysis.severity}</dd></div>
        <div><dt className="text-xs text-slate-500">Business impact</dt><dd className="mt-1">{analysis.business_impact}</dd></div>
        <div><dt className="text-xs text-slate-500">Time sensitivity</dt><dd className="mt-1">{analysis.time_sensitivity}</dd></div>
      </dl>
      <p className="mt-3 text-sm text-slate-700"><span className="font-medium">Why: </span>{analysis.reasoning}</p>
      <p className="mt-2 text-sm text-slate-700"><span className="font-medium">Suggested action: </span>{analysis.suggested_action}</p>
      {analysis.rules_triggered.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
          <span className="text-slate-500">Business rules triggered:</span>
          {analysis.rules_triggered.map((r) => (
            <code key={r} className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-700">{r}</code>
          ))}
        </div>
      )}
      {overridden && (
        <p className="mt-3 flex items-start gap-1.5 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
          The approved priority ({approvedPriority}) differs from this recommendation. Both are kept for audit.
        </p>
      )}
    </section>
  )
}
