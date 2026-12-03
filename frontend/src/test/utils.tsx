import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../context/AuthContext'
import { ToastProvider } from '../context/ToastContext'
import { authService } from '../services/auth'
import { adminService, aiService, customerService, dashboardService } from '../services/misc'
import { ticketService } from '../services/tickets'
import type { Customer, CustomerDetail, DashboardStats, Paginated, Ticket, User } from '../types'

export const agent: User = { id: 3, name: 'Chloe Agent', email: 'agent@x.test', role: 'agent', department_id: 1, department: 'Tech', is_active: true }
export const manager: User = { ...agent, id: 2, name: 'Priya Manager', role: 'manager' }
export const admin: User = { ...agent, id: 1, name: 'Alex Admin', role: 'admin' }

export const makeTicket = (over: Partial<Ticket> = {}): Ticket => ({
  id: 101, customer_id: 7, customer_name: 'Maya Patel', subject: 'Payment deducted but order not confirmed',
  category: 'Payment and Billing', priority: 'High', status: 'In Progress', assigned_employee_id: 3,
  assigned_employee_name: 'Chloe Agent', escalated: false, created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-02T10:00:00Z', due_at: '2026-12-02T18:00:00Z', resolved_at: null, is_overdue: false,
  description: 'I was charged $50 but my order was not confirmed.',
  customer: { id: 7, name: 'Maya Patel', email: 'maya@example.com', phone: null, created_at: '2026-01-01T00:00:00Z' },
  ai_analysis: {
    id: 1, model_name: 'gemini', model_version: 'x', source: 'llm+rules', recommended_category: 'Payment and Billing',
    recommended_priority: 'High', severity: 'High', business_impact: 'Medium', time_sensitivity: 'High',
    reasoning: 'The customer was charged without receiving an order.', suggested_action: 'Verify the transaction and refund.',
    rules_triggered: ['payment_deducted'], created_at: '2026-12-01T10:00:00Z',
  },
  ...over,
})

export const page = <T,>(items: T[], over: Partial<Paginated<T>> = {}): Paginated<T> => ({
  items, page: 1, per_page: 15, total: items.length, pages: 1, ...over,
})

export const stats: DashboardStats = {
  total: 321, new: 21, critical: 7, high: 19, in_progress: 44, unresolved: 130, overdue: 12,
  resolved: 150, unassigned: 9, approaching_due: 5, long_running: 3,
}

export const customer: Customer = { id: 102, name: 'Noah Garcia', email: 'noah@example.com', phone: '+1-555-100-2000', created_at: '2026-01-01T00:00:00Z', total_requests: 4, open_requests: 3, resolved_requests: 1, latest_complaint_at: '2026-12-02T00:00:00Z' }
export const customerDetail: CustomerDetail = {
  ...customer,
  open_complaints: [makeTicket({ id: 501, customer_id: 102, customer_name: 'Noah Garcia', subject: 'Repeated billing issue' })],
  recently_resolved: [makeTicket({ id: 502, customer_id: 102, customer_name: 'Noah Garcia', subject: 'Password reset failure', status: 'Resolved' })],
  repeated_categories: [{ category: 'Payment and Billing', count: 2 }],
}

/** Sensible defaults so any page can render; tests override what they care about. */
export function setupApiDefaults() {
  vi.mocked(dashboardService.stats).mockResolvedValue(stats)
  vi.mocked(dashboardService.priority).mockResolvedValue([{ name: 'Critical', count: 7 }, { name: 'High', count: 19 }, { name: 'Medium', count: 60 }, { name: 'Low', count: 40 }])
  vi.mocked(dashboardService.status).mockResolvedValue([{ name: 'New', count: 21 }, { name: 'In Progress', count: 44 }])
  vi.mocked(dashboardService.category).mockResolvedValue([{ name: 'Security', count: 10 }])
  vi.mocked(dashboardService.recent).mockResolvedValue([makeTicket({ id: 900, subject: 'Recent complaint one' })])
  vi.mocked(dashboardService.updated).mockResolvedValue([makeTicket({ id: 901, subject: 'Updated complaint one' })])
  vi.mocked(dashboardService.attention).mockResolvedValue([makeTicket({ id: 902, priority: 'Critical', subject: 'Critical needs attention' })])
  vi.mocked(dashboardService.overdue).mockResolvedValue([makeTicket({ id: 903, is_overdue: true, subject: 'Overdue complaint one' })])
  vi.mocked(dashboardService.workload).mockResolvedValue([{ employee_id: 3, name: 'Chloe Agent', role: 'agent', open: 4, overdue: 1 }])
  vi.mocked(ticketService.list).mockResolvedValue(page([makeTicket(), makeTicket({ id: 102, subject: 'Delayed delivery', priority: 'Medium', status: 'New', assigned_employee_id: null, assigned_employee_name: null })]))
  vi.mocked(ticketService.get).mockResolvedValue(makeTicket())
  vi.mocked(ticketService.history).mockResolvedValue([
    { id: 2, event_type: 'status_change', updated_by_name: 'Chloe Agent', previous_status: 'New', new_status: 'In Progress', previous_priority: null, new_priority: null, previous_assignee_id: null, new_assignee_id: null, comment: null, override_reason: null, created_at: '2026-12-01T12:00:00Z' },
    { id: 1, event_type: 'created', updated_by_name: 'System', previous_status: null, new_status: 'New', previous_priority: null, new_priority: 'High', previous_assignee_id: null, new_assignee_id: null, comment: 'Ticket created', override_reason: null, created_at: '2026-12-01T10:00:00Z' },
  ])
  vi.mocked(adminService.employees).mockResolvedValue([agent, manager])
  vi.mocked(adminService.departments).mockResolvedValue([{ id: 1, name: 'Tech' }])
  vi.mocked(customerService.list).mockResolvedValue(page([customer]))
  vi.mocked(customerService.get).mockResolvedValue(customerDetail)
  vi.mocked(customerService.requests).mockResolvedValue(page(customerDetail.open_complaints))
  vi.mocked(aiService.chat).mockResolvedValue({ answer: 'ok', tool_calls: [] })
}

export function renderApp(route = '/', user: User | null = agent, customize?: () => void) {
  setupApiDefaults()
  customize?.() // per-test overrides run after the defaults
  if (user) {
    sessionStorage.setItem('support.token', 'test-token')
    vi.mocked(authService.me).mockResolvedValue(user)
  }
  return render(
    <MemoryRouter initialEntries={[route]}>
      <ToastProvider>
        <AuthProvider>
          <App />
        </AuthProvider>
      </ToastProvider>
    </MemoryRouter>,
  )
}
