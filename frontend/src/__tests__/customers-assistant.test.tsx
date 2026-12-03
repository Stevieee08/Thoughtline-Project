import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, type AxiosResponse } from 'axios'
import { aiService, customerService } from '../services/misc'
import { customer, customerDetail, manager, page, renderApp } from '../test/utils'

describe('customers', () => {
  it('lists customers with request counts', async () => {
    renderApp('/customers', manager)
    const row = (await screen.findByRole('link', { name: 'Noah Garcia' })).closest('tr')!
    expect(row).toHaveTextContent('102')
    expect(row).toHaveTextContent('noah@example.com')
    expect(row).toHaveTextContent('+1-555-100-2000')
    const cells = within(row).getAllByRole('cell')
    expect(cells.map((c) => c.textContent)).toEqual(expect.arrayContaining(['4', '3', '1']))
  })

  it('searches customers on the server', async () => {
    renderApp('/customers', manager)
    await screen.findByRole('link', { name: 'Noah Garcia' })
    await userEvent.type(screen.getByLabelText('Search customers'), 'noah')
    await waitFor(() => expect(vi.mocked(customerService.list).mock.calls.at(-1)![0]).toMatchObject({ q: 'noah', page: 1 }))
  })

  it('shows an empty state when nothing matches', async () => {
    renderApp('/customers', manager, () => {
      vi.mocked(customerService.list).mockResolvedValue(page([]))
    })
    expect(await screen.findByText('No customers found')).toBeInTheDocument()
  })

  it('shows the customer profile, unresolved problems, resolved issues and repeated categories', async () => {
    renderApp('/customers/102', manager)
    expect(await screen.findByRole('heading', { name: 'Noah Garcia' })).toBeInTheDocument()
    expect(screen.getByText('Customer ID 102')).toBeInTheDocument()
    expect(screen.getByText('noah@example.com')).toBeInTheDocument()
    const unresolved = screen.getByRole('region', { name: /current unresolved problems/i })
    expect(within(unresolved).getByText('Repeated billing issue')).toBeInTheDocument()
    const resolved = screen.getByRole('region', { name: /recently resolved/i })
    expect(within(resolved).getByText('Password reset failure')).toBeInTheDocument()
    expect(screen.getByRole('note')).toHaveTextContent('Payment and Billing × 2')
    expect(await screen.findByRole('region', { name: /complete ticket history/i })).toBeInTheDocument()
    expect(customerService.get).toHaveBeenCalledWith(102)
  })

  it('shows an error when the customer does not exist', async () => {
    renderApp('/customers/5', manager, () => {
      vi.mocked(customerService.get).mockRejectedValue(new AxiosError('x', '404', undefined, undefined, { status: 404, data: { error: { message: 'Customer not found' } } } as AxiosResponse))
    })
    expect(await screen.findByText('Customer not found')).toBeInTheDocument()
  })

  it('does not break when a customer has no complaints', async () => {
    renderApp('/customers/102', manager, () => {
      vi.mocked(customerService.get).mockResolvedValue({ ...customerDetail, ...customer, open_complaints: [], recently_resolved: [], repeated_categories: [] })
    })
    expect(await screen.findByText('No unresolved problems')).toBeInTheDocument()
    expect(screen.queryByRole('note')).not.toBeInTheDocument()
  })
})

describe('AI assistant', () => {
  it('shows suggested questions and an input', async () => {
    renderApp('/assistant', manager)
    expect(await screen.findByRole('heading', { name: 'AI Assistant' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Which requests are urgent right now?' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /unresolved problems for customer id 102/i })).toBeInTheDocument()
    expect(screen.getByLabelText('Message')).toBeInTheDocument()
  })

  it('sends a typed question and renders the answer with its data source', async () => {
    renderApp('/assistant', manager, () => {
      vi.mocked(aiService.chat).mockResolvedValue({ answer: 'Found 2 matching ticket(s):\n- Ticket #11 [Critical/In Progress]', tool_calls: [{ name: 'get_urgent_requests', ok: true }] })
    })
    await userEvent.type(await screen.findByLabelText('Message'), 'Which requests are urgent right now?')
    await userEvent.click(screen.getByRole('button', { name: /send/i }))
    expect(await screen.findByText(/ticket #11 \[critical\/in progress\]/i)).toBeInTheDocument()
    expect(screen.getByText(/data source: get_urgent_requests/i)).toBeInTheDocument()
    expect(aiService.chat).toHaveBeenCalledWith('Which requests are urgent right now?', [])
    expect(screen.getByLabelText('Message')).toHaveValue('')
  })

  it('shows a loading indicator while waiting', async () => {
    let resolve!: (v: { answer: string; tool_calls: [] }) => void
    renderApp('/assistant', manager, () => {
      vi.mocked(aiService.chat).mockReturnValue(new Promise((r) => { resolve = r }))
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Which tickets are overdue?' }))
    expect(await screen.findByRole('status')).toHaveTextContent(/looking that up/i)
    expect(screen.getByRole('button', { name: /send/i })).toBeDisabled()
    resolve({ answer: 'No matching tickets were found.', tool_calls: [] })
    expect(await screen.findByText('No matching tickets were found.')).toBeInTheDocument()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('keeps conversation history and passes it on follow-up questions', async () => {
    renderApp('/assistant', manager, () => {
      vi.mocked(aiService.chat).mockResolvedValueOnce({ answer: 'First answer', tool_calls: [] }).mockResolvedValueOnce({ answer: 'Second answer', tool_calls: [] })
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Which tickets are overdue?' }))
    await screen.findByText('First answer')
    await userEvent.type(screen.getByLabelText('Message'), 'and billing?')
    await userEvent.click(screen.getByRole('button', { name: /send/i }))
    await screen.findByText('Second answer')
    expect(screen.getByText('Which tickets are overdue?', { selector: 'p' })).toBeInTheDocument()
    expect(vi.mocked(aiService.chat).mock.calls[1][1]).toEqual([
      { role: 'user', content: 'Which tickets are overdue?' }, { role: 'assistant', content: 'First answer', tools: [] },
    ])
  })

  it('shows a clear error when the AI provider is unavailable and keeps the app usable', async () => {
    renderApp('/assistant', manager, () => {
      vi.mocked(aiService.chat).mockRejectedValue(new AxiosError('x', '503', undefined, undefined, { status: 503, data: { error: { code: 'ai_unavailable', message: 'The AI assistant is currently unavailable.' } } } as AxiosResponse))
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Summarise the current support workload.' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The AI assistant is currently unavailable.')
    expect(screen.getByLabelText('Message')).toBeEnabled()
    await userEvent.click(screen.getByRole('link', { name: /support requests/i }))
    expect(await screen.findByRole('heading', { name: 'Support Requests' })).toBeInTheDocument()
  })

  it('does not send empty messages', async () => {
    renderApp('/assistant', manager)
    expect(await screen.findByRole('button', { name: /send/i })).toBeDisabled()
    expect(aiService.chat).not.toHaveBeenCalled()
  })
})
