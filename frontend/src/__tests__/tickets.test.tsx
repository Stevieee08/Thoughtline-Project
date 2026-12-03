import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, type AxiosResponse } from 'axios'
import { ticketService } from '../services/tickets'
import { adminService, customerService } from '../services/misc'
import { agent, makeTicket, manager, page, renderApp, customerDetail } from '../test/utils'

const lastListCall = () => vi.mocked(ticketService.list).mock.calls.at(-1)![0]

describe('ticket table', () => {
  it('renders the required columns and ticket rows', async () => {
    renderApp('/tickets', manager)
    const table = await screen.findByRole('table')
    for (const h of ['ID', 'Customer', 'Subject', 'Category', 'Priority', 'Status', 'Assigned', 'Created', 'SLA due', 'Actions']) {
      expect(within(table).getByRole('columnheader', { name: h })).toBeInTheDocument()
    }
    const row = within(table).getByText('Payment deducted but order not confirmed').closest('tr')!
    expect(row).toHaveTextContent('#101')
    expect(row).toHaveTextContent('Maya Patel')
    expect(row).toHaveTextContent('Payment and Billing')
    expect(row).toHaveTextContent('High')
    expect(row).toHaveTextContent('In Progress')
    expect(row).toHaveTextContent('Chloe Agent')
    const other = within(table).getByText('Delayed delivery').closest('tr')!
    expect(other).toHaveTextContent('Unassigned')
  })

  it('keeps priority and status as separate badges (Critical + In Progress)', async () => {
    renderApp('/tickets', manager, () => {
      vi.mocked(ticketService.list).mockResolvedValue(page([makeTicket({ priority: 'Critical', status: 'In Progress' })]))
    })
    const row = (await screen.findByText(/payment deducted/i)).closest('tr')!
    expect(within(row).getByText('Critical')).toBeInTheDocument()
    expect(within(row).getByText('In Progress')).toBeInTheDocument()
  })

  it('flags overdue SLA dates', async () => {
    renderApp('/tickets', manager, () => {
      vi.mocked(ticketService.list).mockResolvedValue(page([makeTicket({ is_overdue: true })]))
    })
    const row = (await screen.findByText(/payment deducted/i)).closest('tr')!
    expect(row).toHaveTextContent(/overdue/i)
  })

  it('links each ticket to its detail page', async () => {
    renderApp('/tickets', manager)
    await userEvent.click(await screen.findByRole('link', { name: 'View ticket 101' }))
    expect(await screen.findByRole('heading', { name: /payment deducted/i })).toBeInTheDocument()
    expect(ticketService.get).toHaveBeenCalledWith(101)
  })

  it('shows a loading state, then an empty state', async () => {
    renderApp('/tickets', manager, () => {
      vi.mocked(ticketService.list).mockResolvedValue(page([]))
    })
    expect(await screen.findByRole('heading', { name: 'Support Requests' })).toBeInTheDocument()
    expect(await screen.findByText('No support requests found')).toBeInTheDocument()
  })

  it('shows an error state and retries', async () => {
    renderApp('/tickets', manager, () => {
      vi.mocked(ticketService.list)
        .mockRejectedValueOnce(new AxiosError('x', '500', undefined, undefined, { status: 500, data: { error: { message: 'Database unavailable' } } } as AxiosResponse))
        .mockResolvedValue(page([makeTicket()]))
    })
    expect(await screen.findByText('Database unavailable')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /retry/i }))
    expect(await screen.findByText(/payment deducted/i)).toBeInTheDocument()
  })
})

describe('search, filters, sorting, pagination', () => {
  it('sends the search text to the server (debounced)', async () => {
    renderApp('/tickets', manager)
    await screen.findByRole('table')
    await userEvent.type(screen.getByLabelText('Search tickets'), 'refund')
    await waitFor(() => expect(lastListCall().q).toBe('refund'))
    expect(lastListCall().page).toBe(1)
  })

  it('filters by priority, status, category and assignee', async () => {
    renderApp('/tickets', manager)
    await screen.findByRole('table')
    await userEvent.selectOptions(screen.getByLabelText('Filter by priority'), 'Critical')
    await waitFor(() => expect(lastListCall().priority).toBe('Critical'))
    await userEvent.selectOptions(screen.getByLabelText('Filter by status'), 'Resolved')
    await waitFor(() => expect(lastListCall().status).toBe('Resolved'))
    await userEvent.selectOptions(screen.getByLabelText('Filter by category'), 'Security')
    await waitFor(() => expect(lastListCall().category).toBe('Security'))
    await userEvent.selectOptions(screen.getByLabelText('Filter by assignee'), 'unassigned')
    await waitFor(() => expect(lastListCall().assigned_employee_id).toBe('unassigned'))
  })

  it('filters overdue tickets and sorts by priority', async () => {
    renderApp('/tickets', manager)
    await screen.findByRole('table')
    await userEvent.click(screen.getByLabelText('Overdue only'))
    await waitFor(() => expect(lastListCall().overdue).toBe(true))
    await userEvent.selectOptions(screen.getByLabelText('Sort tickets'), 'priority:desc')
    await waitFor(() => expect(lastListCall()).toMatchObject({ sort_by: 'priority', order: 'desc' }))
  })

  it('resets all filters', async () => {
    renderApp('/tickets', manager)
    await screen.findByRole('table')
    await userEvent.selectOptions(screen.getByLabelText('Filter by priority'), 'High')
    await waitFor(() => expect(lastListCall().priority).toBe('High'))
    await userEvent.click(screen.getByRole('button', { name: /reset/i }))
    await waitFor(() => expect(lastListCall().priority).toBeUndefined())
  })

  it('applies filters passed from the dashboard via the URL', async () => {
    renderApp('/tickets?priority=Critical&overdue=true', manager)
    await screen.findByRole('table')
    expect(lastListCall()).toMatchObject({ priority: 'Critical', overdue: true })
  })

  it('paginates through server pages', async () => {
    renderApp('/tickets', manager, () => {
      vi.mocked(ticketService.list).mockResolvedValue(page([makeTicket()], { total: 40, pages: 3 }))
    })
    await screen.findByRole('table')
    expect(screen.getByText('Page 1 of 3')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Previous page' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Next page' }))
    await waitFor(() => expect(lastListCall().page).toBe(2))
  })
})

describe('create ticket form', () => {
  const open = async (customize?: () => void) => {
    renderApp('/tickets', agent, customize)
    await screen.findByRole('table')
    await userEvent.click(screen.getByRole('button', { name: /new request/i }))
    return screen.getByRole('dialog', { name: /new support request/i })
  }

  it('validates before submitting', async () => {
    const dialog = await open()
    await userEvent.click(within(dialog).getByRole('button', { name: /create request/i }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Select a customer')
    expect(ticketService.create).not.toHaveBeenCalled()
  })

  it('creates a ticket for a new customer and opens it', async () => {
    vi.mocked(ticketService.create).mockResolvedValue(makeTicket({ id: 777, ai_status: 'llm+rules' }))
    const dialog = await open()
    await userEvent.click(within(dialog).getByLabelText('New customer'))
    await userEvent.type(within(dialog).getByLabelText('Customer name'), 'Zed Zane')
    await userEvent.type(within(dialog).getByLabelText('Customer email'), 'zed@example.com')
    await userEvent.type(within(dialog).getByLabelText('Subject'), 'Account accessed by someone else')
    await userEvent.type(within(dialog).getByLabelText('Complaint description'), 'An unknown location logged into my account.')
    await userEvent.click(within(dialog).getByRole('button', { name: /create request/i }))
    await waitFor(() => expect(ticketService.create).toHaveBeenCalled())
    expect(vi.mocked(ticketService.create).mock.calls[0][0]).toEqual({
      new_customer: { name: 'Zed Zane', email: 'zed@example.com', phone: undefined },
      subject: 'Account accessed by someone else',
      description: 'An unknown location logged into my account.',
    })
    expect(await screen.findByText('Request #777 created')).toBeInTheDocument()
    await waitFor(() => expect(ticketService.get).toHaveBeenCalledWith(777))
  })

  it('previews the AI analysis with reasoning and suggested action', async () => {
    vi.mocked(ticketService.analyse).mockResolvedValue({
      category: 'Security', recommended_priority: 'Critical', severity: 'High', business_impact: 'High', time_sensitivity: 'High',
      reasoning: 'Possible unauthorised access to a customer account.', suggested_action: 'Escalate to the security team.',
      rules_triggered: ['account_compromise'], source: 'llm+rules', model_name: 'gemini', ai_error: null,
    })
    const dialog = await open()
    await userEvent.type(within(dialog).getByLabelText('Complaint description'), 'Someone else accessed my account.')
    await userEvent.click(within(dialog).getByRole('button', { name: /preview ai analysis/i }))
    expect(await within(dialog).findByText(/possible unauthorised access/i)).toBeInTheDocument()
    expect(within(dialog).getByText(/escalate to the security team/i)).toBeInTheDocument()
    const card = within(dialog).getByRole('region', { name: /ai analysis preview/i })
    expect(within(card).getByText('Critical')).toBeInTheDocument()
    expect(within(dialog).getByText('account_compromise')).toBeInTheDocument()
  })

  it('allows manual priority when AI is unavailable and shows server errors', async () => {
    vi.mocked(ticketService.create).mockRejectedValue(new AxiosError('x', '422', undefined, undefined, { status: 422, data: { error: { message: 'Validation failed' } } } as AxiosResponse))
    const dialog = await open(() => {
      vi.mocked(customerService.list).mockResolvedValue(page([customerDetail]))
    })
    await userEvent.type(within(dialog).getByLabelText('Search customers'), 'noah')
    await userEvent.click(await within(dialog).findByRole('button', { name: /noah garcia/i }))
    await userEvent.type(within(dialog).getByLabelText('Subject'), 'Cannot log in')
    await userEvent.type(within(dialog).getByLabelText('Complaint description'), 'Password reset email never arrives.')
    await userEvent.selectOptions(within(dialog).getByLabelText(/^Priority/), 'High')
    await userEvent.click(within(dialog).getByRole('button', { name: /create request/i }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Validation failed')
    expect(vi.mocked(ticketService.create).mock.calls[0][0]).toMatchObject({ customer_id: 102, priority: 'High' })
  })
})

describe('ticket detail', () => {
  it('shows the full ticket: customer, AI recommendation with reasoning, history', async () => {
    renderApp('/tickets/101', manager)
    expect(await screen.findByRole('heading', { name: /payment deducted/i })).toBeInTheDocument()
    expect(screen.getByText('Ticket #101')).toBeInTheDocument()
    expect(screen.getByText(/i was charged \$50/i)).toBeInTheDocument()
    const ai = screen.getByRole('region', { name: /ai recommendation/i })
    expect(within(ai).getByText(/charged without receiving an order/i)).toBeInTheDocument()
    expect(within(ai).getByText(/verify the transaction and refund/i)).toBeInTheDocument()
    const hist = await screen.findByRole('list', { name: /activity history/i })
    expect(within(hist).getByText(/status changed: new → in progress/i)).toBeInTheDocument()
    expect(within(hist).getByText(/ticket created/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /maya patel/i })).toHaveAttribute('href', '/customers/7')
  })

  it('notes when the approved priority differs from the AI recommendation', async () => {
    renderApp('/tickets/101', manager, () => {
      vi.mocked(ticketService.get).mockResolvedValue(makeTicket({ priority: 'Low' }))
    })
    expect(await screen.findByText(/differs from this recommendation/i)).toBeInTheDocument()
  })

  it('updates the status and reloads the ticket', async () => {
    vi.mocked(ticketService.setStatus).mockResolvedValue(makeTicket({ status: 'Resolved' }))
    renderApp('/tickets/101', agent)
    await screen.findByRole('heading', { name: /payment deducted/i })
    await userEvent.selectOptions(screen.getByLabelText('New status'), 'Resolved')
    await userEvent.type(screen.getByLabelText('Status comment'), 'Refund issued')
    vi.mocked(ticketService.get).mockResolvedValue(makeTicket({ status: 'Resolved' }))
    await userEvent.click(screen.getByRole('button', { name: /update status/i }))
    await waitFor(() => expect(ticketService.setStatus).toHaveBeenCalledWith(101, 'Resolved', 'Refund issued'))
    expect(await screen.findByText('Status updated')).toBeInTheDocument()
    await waitFor(() => expect(ticketService.get).toHaveBeenCalledTimes(2))
  })

  it('lets a manager assign and override priority with a reason', async () => {
    vi.mocked(ticketService.assign).mockResolvedValue(makeTicket())
    vi.mocked(ticketService.setPriority).mockResolvedValue(makeTicket())
    renderApp('/tickets/101', manager)
    await screen.findByRole('heading', { name: /payment deducted/i })
    await waitFor(() => expect(adminService.employees).toHaveBeenCalled())
    await userEvent.selectOptions(await screen.findByLabelText('Assign to'), '3')
    await userEvent.click(screen.getByRole('button', { name: 'Assign' }))
    await waitFor(() => expect(ticketService.assign).toHaveBeenCalledWith(101, 3))
    await userEvent.selectOptions(screen.getByLabelText('Approved priority'), 'Critical')
    await userEvent.type(screen.getByLabelText('Priority change reason'), 'VIP customer')
    await userEvent.click(screen.getByRole('button', { name: /update priority/i }))
    await waitFor(() => expect(ticketService.setPriority).toHaveBeenCalledWith(101, 'Critical', 'VIP customer'))
  })

  it('hides manager-only controls from agents and disables edits on tickets they do not own', async () => {
    renderApp('/tickets/101', agent, () => {
      vi.mocked(ticketService.get).mockResolvedValue(makeTicket({ assigned_employee_id: 99, assigned_employee_name: 'Someone Else' }))
    })
    await screen.findByRole('heading', { name: /payment deducted/i })
    expect(screen.queryByLabelText('Approved priority')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /escalate/i })).not.toBeInTheDocument()
    expect(screen.getByLabelText('New status')).toBeDisabled()
  })

  it('lets an agent claim an unassigned ticket', async () => {
    vi.mocked(ticketService.assign).mockResolvedValue(makeTicket())
    renderApp('/tickets/101', agent, () => {
      vi.mocked(ticketService.get).mockResolvedValue(makeTicket({ assigned_employee_id: null, assigned_employee_name: null }))
    })
    await userEvent.click(await screen.findByRole('button', { name: /assign to me/i }))
    await waitFor(() => expect(ticketService.assign).toHaveBeenCalledWith(101, agent.id))
  })

  it('adds an internal note', async () => {
    vi.mocked(ticketService.comment).mockResolvedValue({})
    renderApp('/tickets/101', agent)
    await screen.findByRole('heading', { name: /payment deducted/i })
    await userEvent.type(screen.getByLabelText('Add internal note'), 'Called the customer')
    await userEvent.click(screen.getByRole('button', { name: 'Add note' }))
    await waitFor(() => expect(ticketService.comment).toHaveBeenCalledWith(101, 'Called the customer'))
    expect(await screen.findByText('Note added')).toBeInTheDocument()
  })

  it('surfaces backend permission errors as a toast', async () => {
    vi.mocked(ticketService.setStatus).mockRejectedValue(new AxiosError('x', '403', undefined, undefined, { status: 403, data: { error: { message: 'You can only update tickets assigned to you' } } } as AxiosResponse))
    renderApp('/tickets/101', agent)
    await screen.findByRole('heading', { name: /payment deducted/i })
    await userEvent.selectOptions(screen.getByLabelText('New status'), 'Closed')
    await userEvent.click(screen.getByRole('button', { name: /update status/i }))
    expect(await screen.findByText('You can only update tickets assigned to you')).toBeInTheDocument()
  })

  it('shows an error state for a missing ticket', async () => {
    renderApp('/tickets/9999', agent, () => {
      vi.mocked(ticketService.get).mockRejectedValue(new AxiosError('x', '404', undefined, undefined, { status: 404, data: { error: { message: 'Support request not found' } } } as AxiosResponse))
    })
    expect(await screen.findByText('Support request not found')).toBeInTheDocument()
  })
})
