// Feature: home-page-ui, Integration: HomePage full render
import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { Provider } from 'react-redux'
import { PersistGate } from 'redux-persist/integration/react'
import { ThemeProvider } from 'next-themes'
import { MemoryRouter } from 'react-router-dom'
import { store, persistor } from '@/store/store'
import HomePage from './HomePage'

function TestWrapper({ children }: { children: React.ReactNode }) {
  return (
    <Provider store={store}>
      <PersistGate loading={null} persistor={persistor}>
        <ThemeProvider attribute="class" defaultTheme="dark" enableSystem={false}>
          <MemoryRouter>
            {children}
          </MemoryRouter>
        </ThemeProvider>
      </PersistGate>
    </Provider>
  )
}

describe('HomePage integration smoke test', () => {
  it('renders without throwing and has key landmarks', () => {
    render(
      <TestWrapper>
        <HomePage />
      </TestWrapper>
    )

    // Sidebar navigation landmark — Sidebar uses <aside aria-label="Sidebar navigation">
    expect(screen.getByRole('complementary', { name: 'Sidebar navigation', hidden: true })).toBeTruthy()

    // Main content area
    expect(screen.getByRole('main')).toBeTruthy()

    // Right panel aside — RightPanel uses <aside aria-label="Right panel">
    expect(screen.getByRole('complementary', { name: 'Right panel', hidden: true })).toBeTruthy()

    // Key text content
    expect(screen.getByText('Indian Legal AI')).toBeTruthy()
    expect(screen.getByText(/Understand Indian Laws/i)).toBeTruthy()
    expect(screen.getByPlaceholderText('Ask a legal question...')).toBeTruthy()
  })
})
