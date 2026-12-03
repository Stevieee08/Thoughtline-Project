import '@testing-library/jest-dom/vitest'
import { afterEach, beforeEach, vi } from 'vitest'
import { cleanup } from '@testing-library/react'

// Network-facing services are auto-mocked for every test; individual tests set return values.
vi.mock('../services/auth')
vi.mock('../services/tickets')
vi.mock('../services/misc')

beforeEach(() => {
  vi.resetAllMocks()
})

afterEach(() => {
  cleanup()
  sessionStorage.clear()
})

// Recharts' ResponsiveContainer needs ResizeObserver; jsdom has none.
class RO {
  observe() {}
  unobserve() {}
  disconnect() {}
}
;(globalThis as unknown as { ResizeObserver: typeof RO }).ResizeObserver = RO
