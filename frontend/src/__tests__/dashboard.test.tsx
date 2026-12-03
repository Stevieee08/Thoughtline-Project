import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { dashboardService } from '../services/misc'
import { manager, renderApp, stats } from '../test/utils'

describe('dashboard', () => {
  it('renders every statistic from the API response', async () => {
    renderApp('/', manager)
    await screen.findByText('Total requests') // skeleton cards share the region label; wait for real data
    const region = screen.getByLabelText('Key statistics')
    for (const [label, value] of [
      ['Total requests', stats.total], ['New', stats.new], ['Critical (open)', stats.critical], ['High priority (open)', stats.high],
      ['In progress', stats.in_progress], ['Unresolved', stats.unresolved], ['Overdue', stats.overdue], ['Resolved', stats.resolved],
    ] as const) {
      const card = within(region).getByText(label).closest('div')!.parentElement!
      expect(within(card).getByText(String(value))).toBeInTheDocument()
    }
    expect(dashboardService.stats).toHaveBeenCalledTimes(1)
  })

  it('shows SLA watch figures', async () => {
    renderApp('/', manager)
    const watch = await screen.findByLabelText('SLA watch')
    expect(watch).toHaveTextContent('5 approaching due date')
    expect(watch).toHaveTextContent('9 unassigned')
  })

  it('shows overdue and critical sections prominently with real rows', async () => {
    renderApp('/', manager)
    const overdue = await screen.findByRole('region', { name: 'Overdue requests' })
    expect(await within(overdue).findByText('Overdue complaint one')).toBeInTheDocument()
    expect(within(overdue).getAllByText(/overdue/i).length).toBeGreaterThan(0)
    const attention = screen.getByRole('region', { name: /needing attention/i })
    expect(await within(attention).findByText('Critical needs attention')).toBeInTheDocument()
    expect(await screen.findByText('Recent complaint one')).toBeInTheDocument()
    expect(await screen.findByText('Updated complaint one')).toBeInTheDocument()
  })

  it('exposes chart data accessibly and offers a table view', async () => {
    renderApp('/', manager)
    const chart = await screen.findByRole('img', { name: /priority distribution/i })
    expect(chart).toHaveAccessibleName(expect.stringContaining('Critical 7'))
    const section = screen.getByRole('region', { name: 'Priority distribution' })
    await userEvent.click(within(section).getByRole('button', { name: /table/i }))
    const row = within(section).getByRole('row', { name: /critical/i })
    expect(row).toHaveTextContent('7')
  })

  it('shows employee workload to managers', async () => {
    renderApp('/', manager)
    const w = await screen.findByRole('region', { name: 'Employee workload' })
    expect(await within(w).findByText('Chloe Agent')).toBeInTheDocument()
    expect(within(w).getByText('4')).toBeInTheDocument()
  })

  it('shows an error state with a working retry when stats fail, while other sections still load', async () => {
    renderApp('/', manager, () => {
      vi.mocked(dashboardService.stats).mockRejectedValueOnce(new Error('boom')).mockResolvedValue(stats)
    })
    expect(await screen.findByText('Could not load data')).toBeInTheDocument()
    expect(await screen.findByText('Recent complaint one')).toBeInTheDocument() // independent sections unaffected
    await userEvent.click(screen.getAllByRole('button', { name: /retry/i })[0])
    const region = await screen.findByLabelText('Key statistics')
    expect(within(region).getByText('321')).toBeInTheDocument()
    expect(dashboardService.stats).toHaveBeenCalledTimes(2)
  })

  it('shows loading skeletons before data arrives', async () => {
    renderApp('/', manager, () => {
      vi.mocked(dashboardService.stats).mockReturnValue(new Promise(() => {}))
    })
    await screen.findByRole('heading', { name: 'Dashboard' })
    expect(screen.queryByText('Total requests')).not.toBeInTheDocument()
  })
})
