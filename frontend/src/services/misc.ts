import { api } from './api'
import type {
  AuditLog, ChatMessage, Customer, CustomerDetail, DashboardStats, Department, DistItem, Paginated,
  SLARule, Ticket, User, WorkloadItem,
} from '../types'

export const dashboardService = {
  stats: () => api.get<DashboardStats>('/dashboard/stats').then((r) => r.data),
  priority: () => api.get<{ items: DistItem[] }>('/dashboard/priority-distribution').then((r) => r.data.items),
  status: () => api.get<{ items: DistItem[] }>('/dashboard/status-distribution').then((r) => r.data.items),
  category: () => api.get<{ items: DistItem[] }>('/dashboard/category-distribution').then((r) => r.data.items),
  recent: () => api.get<{ items: Ticket[] }>('/dashboard/recent-requests').then((r) => r.data.items),
  updated: () => api.get<{ items: Ticket[] }>('/dashboard/recently-updated').then((r) => r.data.items),
  attention: () => api.get<{ items: Ticket[] }>('/dashboard/attention').then((r) => r.data.items),
  overdue: () => api.get<{ items: Ticket[] }>('/dashboard/overdue').then((r) => r.data.items),
  workload: () => api.get<{ items: WorkloadItem[] }>('/dashboard/workload').then((r) => r.data.items),
}

export const customerService = {
  list: (params: { q?: string; page?: number; per_page?: number }) =>
    api.get<Paginated<Customer>>('/customers', { params }).then((r) => r.data),
  get: (id: number) => api.get<CustomerDetail>(`/customers/${id}`).then((r) => r.data),
  requests: (id: number, page = 1) =>
    api.get<Paginated<Ticket>>(`/customers/${id}/requests`, { params: { page, per_page: 10 } }).then((r) => r.data),
}

export interface EmployeeInput {
  name?: string
  email?: string
  password?: string
  role?: User['role']
  department_id?: number | null
  is_active?: boolean
}

export const adminService = {
  employees: () => api.get<{ items: User[] }>('/employees').then((r) => r.data.items),
  createEmployee: (b: EmployeeInput) => api.post<User>('/employees', b).then((r) => r.data),
  updateEmployee: (id: number, b: EmployeeInput) => api.put<User>(`/employees/${id}`, b).then((r) => r.data),
  departments: () => api.get<{ items: Department[] }>('/departments').then((r) => r.data.items),
  slaRules: () => api.get<{ items: SLARule[] }>('/sla-rules').then((r) => r.data.items),
  updateSla: (priority: string, b: { resolve_hours: number; warn_hours: number }, recalculate: boolean) =>
    api.put<SLARule & { recalculated: number }>(`/sla-rules/${priority}`, b, { params: recalculate ? { recalculate: 'true' } : {} })
      .then((r) => r.data),
  auditLogs: (page: number, action?: string) =>
    api.get<Paginated<AuditLog>>('/audit-logs', { params: { page, per_page: 25, action: action || undefined } }).then((r) => r.data),
  settings: () => api.get<Record<string, unknown>>('/settings').then((r) => r.data),
}

export const aiService = {
  chat: (message: string, history: ChatMessage[]) =>
    api
      .post<{ answer: string; tool_calls: { name: string; ok: boolean }[] }>('/ai/chat', {
        message,
        history: history.filter((m) => !m.error).slice(-10).map(({ role, content }) => ({ role, content })),
      })
      .then((r) => r.data),
}
