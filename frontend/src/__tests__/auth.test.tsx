import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, type AxiosResponse } from 'axios'
import { authService } from '../services/auth'
import { admin, agent, manager, renderApp } from '../test/utils'

const apiError = (status: number, message: string) =>
  new AxiosError(message, String(status), undefined, undefined, { status, data: { error: { message } } } as AxiosResponse)

describe('login form', () => {
  it('renders the login page when logged out', () => {
    renderApp('/', null)
    expect(screen.getByRole('heading', { name: /support desk/i })).toBeInTheDocument()
    expect(screen.getByLabelText(/email/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /log in/i })).toBeInTheDocument()
  })

  it('validates required fields without calling the API', async () => {
    renderApp('/login', null)
    await userEvent.click(screen.getByRole('button', { name: /log in/i }))
    expect(await screen.findByText('Email is required')).toBeInTheDocument()
    expect(screen.getByText('Password is required')).toBeInTheDocument()
    expect(authService.login).not.toHaveBeenCalled()
  })

  it('validates email format', async () => {
    renderApp('/login', null)
    await userEvent.type(screen.getByLabelText(/email/i), 'not-an-email')
    await userEvent.type(screen.getByLabelText(/password/i), 'x')
    await userEvent.click(screen.getByRole('button', { name: /log in/i }))
    expect(await screen.findByText('Enter a valid email address')).toBeInTheDocument()
    expect(authService.login).not.toHaveBeenCalled()
  })

  it('shows the server error for invalid credentials', async () => {
    vi.mocked(authService.login).mockRejectedValue(apiError(401, 'Invalid email or password'))
    renderApp('/login', null)
    await userEvent.type(screen.getByLabelText(/email/i), 'a@b.co')
    await userEvent.type(screen.getByLabelText(/password/i), 'wrong')
    await userEvent.click(screen.getByRole('button', { name: /log in/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password')
  })

  it('logs in and lands on the dashboard', async () => {
    vi.mocked(authService.login).mockResolvedValue({ token: 'tok', user: agent })
    renderApp('/login', null)
    await userEvent.type(screen.getByLabelText(/email/i), 'agent@x.test')
    await userEvent.type(screen.getByLabelText(/password/i), 'secret')
    await userEvent.click(screen.getByRole('button', { name: /log in/i }))
    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
    expect(authService.login).toHaveBeenCalledWith('agent@x.test', 'secret')
    expect(sessionStorage.getItem('support.token')).toBe('tok')
  })
})

describe('protected routes and navigation', () => {
  it('redirects unauthenticated users to login', async () => {
    renderApp('/tickets', null)
    expect(await screen.findByRole('button', { name: /log in/i })).toBeInTheDocument()
  })

  it('shows role-aware navigation for an agent', async () => {
    renderApp('/', agent)
    await screen.findByRole('heading', { name: 'Dashboard' })
    const nav = screen.getByRole('navigation', { name: /main/i })
    expect(nav).toHaveTextContent('Support Requests')
    expect(nav).toHaveTextContent('AI Assistant')
    expect(nav).not.toHaveTextContent('Audit Log')
    expect(nav).not.toHaveTextContent('Team')
  })

  it('shows Team to managers but not admin-only pages', async () => {
    renderApp('/', manager)
    await screen.findByRole('heading', { name: 'Dashboard' })
    const nav = screen.getByRole('navigation', { name: /main/i })
    expect(nav).toHaveTextContent('Team')
    expect(nav).not.toHaveTextContent('Audit Log')
  })

  it('shows all sections to admins', async () => {
    renderApp('/', admin)
    await screen.findByRole('heading', { name: 'Dashboard' })
    const nav = screen.getByRole('navigation', { name: /main/i })
    expect(nav).toHaveTextContent('Audit Log')
    expect(nav).toHaveTextContent('SLA & Settings')
  })

  it('blocks an agent who navigates directly to an admin page', async () => {
    renderApp('/audit', agent)
    expect(await screen.findByText('Access denied')).toBeInTheDocument()
  })

  it('navigates between pages using the sidebar', async () => {
    renderApp('/', agent)
    await screen.findByRole('heading', { name: 'Dashboard' })
    await userEvent.click(screen.getByRole('link', { name: /support requests/i }))
    expect(await screen.findByRole('heading', { name: 'Support Requests' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('link', { name: /customers/i }))
    expect(await screen.findByRole('heading', { name: 'Customers' })).toBeInTheDocument()
  })

  it('logs out and returns to the login page', async () => {
    vi.mocked(authService.logout).mockResolvedValue({})
    renderApp('/', agent)
    await screen.findByRole('heading', { name: 'Dashboard' })
    await userEvent.click(screen.getByRole('button', { name: /log out/i }))
    await waitFor(() => expect(screen.getByRole('button', { name: /log in/i })).toBeInTheDocument())
    expect(authService.logout).toHaveBeenCalled()
    expect(sessionStorage.getItem('support.token')).toBeNull()
  })
})
