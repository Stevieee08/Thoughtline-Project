import { api } from './api'
import type { AIAnalysis, Category, HistoryItem, Paginated, Priority, Status, Ticket, TicketFilters } from '../types'

export interface CreateTicketInput {
  customer_id?: number
  new_customer?: { name: string; email: string; phone?: string }
  subject: string
  description: string
  category?: Category
  priority?: Priority
  override_reason?: string
}

export interface AnalysisPreview extends Omit<AIAnalysis, 'id' | 'created_at' | 'model_version' | 'recommended_category' | 'recommended_priority'> {
  category: Category
  recommended_priority: Priority
  ai_error: string | null
}

function params(f: TicketFilters) {
  const p: Record<string, string | number> = {}
  for (const [k, v] of Object.entries(f)) {
    if (v === undefined || v === '' || v === false) continue
    p[k] = v === true ? 'true' : (v as string | number)
  }
  return p
}

export const ticketService = {
  list: (f: TicketFilters) => api.get<Paginated<Ticket>>('/requests', { params: params(f) }).then((r) => r.data),
  get: (id: number) => api.get<Ticket>(`/requests/${id}`).then((r) => r.data),
  create: (body: CreateTicketInput) => api.post<Ticket>('/requests', body).then((r) => r.data),
  update: (id: number, body: Partial<Pick<Ticket, 'subject' | 'description' | 'category'>>) =>
    api.put<Ticket>(`/requests/${id}`, body).then((r) => r.data),
  setStatus: (id: number, status: Status, comment?: string) =>
    api.patch<Ticket>(`/requests/${id}/status`, { status, comment }).then((r) => r.data),
  setPriority: (id: number, priority: Priority, reason?: string) =>
    api.patch<Ticket>(`/requests/${id}/priority`, { priority, reason }).then((r) => r.data),
  assign: (id: number, employee_id: number | null) =>
    api.patch<Ticket>(`/requests/${id}/assign`, { employee_id }).then((r) => r.data),
  escalate: (id: number, reason?: string) =>
    api.post<Ticket>(`/requests/${id}/escalate`, { reason }).then((r) => r.data),
  history: (id: number) => api.get<{ items: HistoryItem[] }>(`/requests/${id}/history`).then((r) => r.data.items),
  comment: (id: number, comment: string) => api.post(`/requests/${id}/comments`, { comment }).then((r) => r.data),
  analyse: (subject: string, description: string) =>
    api.post<AnalysisPreview>('/ai/analyse-ticket', { subject, description }).then((r) => r.data),
}
