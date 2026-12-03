export const PRIORITIES = ['Critical', 'High', 'Medium', 'Low'] as const
export const STATUSES = ['New', 'Assigned', 'In Progress', 'Waiting for Customer', 'Resolved', 'Closed'] as const
export const CATEGORIES = [
  'Technical Issue', 'Payment and Billing', 'Account Access', 'Security',
  'Service Outage', 'Delivery', 'General Complaint', 'Other',
] as const

export type Priority = (typeof PRIORITIES)[number]
export type Status = (typeof STATUSES)[number]
export type Category = (typeof CATEGORIES)[number]
export type Role = 'agent' | 'manager' | 'admin'

export interface User {
  id: number
  name: string
  email?: string
  role: Role
  department_id: number | null
  department: string | null
  is_active: boolean
  created_at?: string
}

export interface AIAnalysis {
  id: number
  model_name: string
  model_version: string | null
  source: 'llm+rules' | 'rules_only'
  recommended_category: Category
  recommended_priority: Priority
  severity: string
  business_impact: string
  time_sensitivity: string
  reasoning: string
  suggested_action: string
  rules_triggered: string[]
  created_at: string
}

export interface Customer {
  id: number
  name: string
  email: string
  phone: string | null
  created_at: string
  total_requests?: number
  open_requests?: number
  resolved_requests?: number
  latest_complaint_at?: string | null
}

export interface Ticket {
  id: number
  customer_id: number
  customer_name: string
  subject: string
  category: Category
  priority: Priority
  status: Status
  assigned_employee_id: number | null
  assigned_employee_name: string | null
  escalated: boolean
  created_at: string
  updated_at: string
  due_at: string | null
  resolved_at: string | null
  is_overdue: boolean
  description?: string
  customer?: Customer
  ai_analysis?: AIAnalysis | null
  ai_status?: 'llm+rules' | 'rules_only'
  ai_error?: string | null
}

export interface HistoryItem {
  id: number
  event_type: string
  updated_by_name: string
  previous_status: Status | null
  new_status: Status | null
  previous_priority: Priority | null
  new_priority: Priority | null
  previous_assignee_id: number | null
  new_assignee_id: number | null
  comment: string | null
  override_reason: string | null
  created_at: string
}

export interface Paginated<T> {
  items: T[]
  page: number
  per_page: number
  total: number
  pages: number
}

export interface DashboardStats {
  total: number
  new: number
  critical: number
  high: number
  in_progress: number
  unresolved: number
  overdue: number
  resolved: number
  unassigned: number
  approaching_due: number
  long_running: number
}

export interface DistItem { name: string; count: number }
export interface WorkloadItem { employee_id: number; name: string; role: Role; open: number; overdue: number }
export interface SLARule { id: number; priority: Priority; resolve_hours: number; warn_hours: number }
export interface Department { id: number; name: string }
export interface AuditLog {
  id: number
  employee_name: string | null
  action: string
  entity_type: string
  entity_id: number | null
  details: string | null
  created_at: string
}

export interface CustomerDetail extends Customer {
  open_complaints: Ticket[]
  recently_resolved: Ticket[]
  repeated_categories: { category: Category; count: number }[]
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  error?: boolean
  tools?: string[]
}

export interface TicketFilters {
  q?: string
  priority?: string
  status?: string
  category?: string
  assigned_employee_id?: string
  overdue?: boolean
  sort_by?: string
  order?: 'asc' | 'desc'
  page?: number
  per_page?: number
  customer_id?: number
}
