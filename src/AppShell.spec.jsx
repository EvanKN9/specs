import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const auth = vi.hoisted(() => ({ loading: false, sessionExpired: false, user: null }))

vi.mock('./auth/context', () => ({ useAuth: () => auth }))
vi.mock('./App.jsx', () => ({ default: ({ onSignedOut }) => <><p>Private app content</p><button onClick={onSignedOut}>Sign out test</button></> }))
vi.mock('./auth/AuthScreen.jsx', () => ({ AuthScreen: ({ onCancel, onSuccess }) => <><p>Authentication screen</p><button onClick={onSuccess}>Complete sign in</button><button onClick={onCancel}>Back to home test</button></> }))

import AppShell from './AppShell'

beforeEach(() => {
  auth.loading = false
  auth.sessionExpired = false
  auth.user = null
})

describe('AppShell access flow', () => {
  it('shows a loading state while the session is loading', () => {
    auth.loading = true
    render(<AppShell />)
    expect(screen.getByText('Loading your session…')).toBeInTheDocument()
    expect(screen.queryByText('Private app content')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Get started/i })).not.toBeInTheDocument()
  })

  it('sends a signed-out visitor from landing to authentication without rendering app content', () => {
    render(<AppShell />)
    expect(screen.getByRole('button', { name: /Get started/i })).toBeInTheDocument()
    expect(screen.queryByText('Private app content')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Get started/i }))

    expect(screen.getByText('Authentication screen')).toBeInTheDocument()
  })

  it('opens authentication from the landing sign-in control', () => {
    render(<AppShell />)

    fireEvent.click(screen.getAllByRole('button', { name: 'Sign in' })[0])

    expect(screen.getByText('Authentication screen')).toBeInTheDocument()
  })

  it('shows a session-expired alert on landing after an authenticated request is rejected', () => {
    auth.sessionExpired = true
    render(<AppShell />)

    expect(screen.getByRole('alert')).toHaveTextContent('Your session expired. Please sign in again.')
  })

  it('shows the app immediately for a signed-in visitor, never landing or auth', () => {
    auth.user = { id: 'user-a', email: 'person@example.test' }
    render(<AppShell />)

    expect(screen.getByText('Private app content')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Get started/i })).not.toBeInTheDocument()
    expect(screen.queryByText('Authentication screen')).not.toBeInTheDocument()
  })

  it('enters the app when a signed-out authentication session becomes available', () => {
    const { rerender } = render(<AppShell />)
    fireEvent.click(screen.getByRole('button', { name: /Get started/i }))
    expect(screen.getByText('Authentication screen')).toBeInTheDocument()
    auth.user = { id: 'user-a', email: 'person@example.test' }
    rerender(<AppShell />)

    expect(screen.getByText('Private app content')).toBeInTheDocument()
    expect(screen.queryByText('Authentication screen')).not.toBeInTheDocument()
  })

  it('returns to landing after sign-out', () => {
    auth.user = { id: 'user-a', email: 'person@example.test' }
    const { rerender } = render(<AppShell />)

    fireEvent.click(screen.getByRole('button', { name: 'Sign out test' }))
    auth.user = null
    rerender(<AppShell />)

    expect(screen.getByRole('button', { name: /Get started/i })).toBeInTheDocument()
  })

  it('returns to landing when an authenticated session ends after signing in from auth', () => {
    const { rerender } = render(<AppShell />)
    fireEvent.click(screen.getByRole('button', { name: /Get started/i }))
    fireEvent.click(screen.getByRole('button', { name: 'Complete sign in' }))
    auth.user = { id: 'user-a', email: 'person@example.test' }
    rerender(<AppShell />)
    expect(screen.getByText('Private app content')).toBeInTheDocument()

    auth.user = null
    rerender(<AppShell />)

    expect(screen.getByRole('button', { name: /Get started/i })).toBeInTheDocument()
  })

  it('returns from auth to landing when the visitor chooses back to home', () => {
    render(<AppShell />)
    fireEvent.click(screen.getByRole('button', { name: /Get started/i }))
    fireEvent.click(screen.getByRole('button', { name: 'Back to home test' }))

    expect(screen.getByRole('button', { name: /Get started/i })).toBeInTheDocument()
  })
})
