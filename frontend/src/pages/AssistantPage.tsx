import { Bot, Loader2, Send, User as UserIcon, Wrench } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { PageHeader } from '../components/common/Misc'
import { errorMessage } from '../services/api'
import { aiService } from '../services/misc'
import type { ChatMessage } from '../types'

export const SUGGESTIONS = [
  'Which requests are urgent right now?',
  'Show all critical unresolved tickets.',
  'What are the unresolved problems for customer ID 102?',
  'Which tickets are overdue?',
  'Which customers have the most pending complaints?',
  'Show all unresolved billing issues.',
  'Summarise the current support workload.',
  'Which tickets need immediate attention?',
]

export default function AssistantPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: 'smooth' })
  }, [messages, loading])

  const send = async (text: string) => {
    const message = text.trim()
    if (!message || loading) return
    const history = messages
    setMessages((m) => [...m, { role: 'user', content: message }])
    setInput('')
    setLoading(true)
    try {
      const res = await aiService.chat(message, history)
      setMessages((m) => [...m, { role: 'assistant', content: res.answer, tools: res.tool_calls.map((t) => t.name) }])
    } catch (e) {
      setMessages((m) => [...m, { role: 'assistant', content: errorMessage(e, 'The assistant could not answer.'), error: true }])
    } finally {
      setLoading(false)
    }
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    send(input)
  }

  return (
    <>
      <PageHeader title="AI Assistant" subtitle="Ask questions about live support data. Answers come from backend tools querying the database, never from guesses." />
      <div className="card flex h-[calc(100vh-13rem)] min-h-96 flex-col overflow-hidden">
        <div className="flex-1 space-y-4 overflow-y-auto p-4" aria-live="polite" aria-label="Conversation">
          {messages.length === 0 && (
            <div className="mx-auto max-w-xl pt-6 text-center">
              <Bot className="mx-auto h-9 w-9 text-blue-600" aria-hidden />
              <p className="mt-2 text-sm font-medium text-slate-800">What would you like to know?</p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((s) => (
                  <button key={s} className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 shadow-sm hover:border-blue-300 hover:bg-blue-50" onClick={() => send(s)}>{s}</button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => (
            <div key={i} className={`flex gap-3 ${m.role === 'user' ? 'flex-row-reverse' : ''}`}>
              <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${m.role === 'user' ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600'}`}>
                {m.role === 'user' ? <UserIcon className="h-4 w-4" aria-hidden /> : <Bot className="h-4 w-4" aria-hidden />}
              </span>
              <div className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm ${m.role === 'user' ? 'bg-blue-600 text-white' : m.error ? 'border border-red-200 bg-red-50 text-red-800' : 'bg-slate-100 text-slate-800'}`} role={m.error ? 'alert' : undefined}>
                <p className="whitespace-pre-wrap">{m.content}</p>
                {m.tools && m.tools.length > 0 && (
                  <p className="mt-2 flex items-center gap-1 text-xs text-slate-500"><Wrench className="h-3 w-3" aria-hidden /> Data source: {[...new Set(m.tools)].join(', ')}</p>
                )}
              </div>
            </div>
          ))}
          {loading && (
            <div className="flex items-center gap-2 text-sm text-slate-500" role="status">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> Looking that up…
            </div>
          )}
          <div ref={endRef} />
        </div>
        <form onSubmit={onSubmit} className="flex gap-2 border-t border-slate-200 p-3">
          <input aria-label="Message" className="input" placeholder="Ask about tickets, customers, SLAs…" maxLength={2000} value={input} onChange={(e) => setInput(e.target.value)} disabled={loading} />
          <button className="btn-primary" disabled={loading || !input.trim()}><Send className="h-4 w-4" aria-hidden /> Send</button>
        </form>
      </div>
    </>
  )
}
