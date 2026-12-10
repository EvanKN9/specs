import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const auth = vi.hoisted(() => ({
  configurationError: null,
  signInWithGoogle: vi.fn(),
  signInWithPassword: vi.fn(),
  signUp: vi.fn(),
}))

vi.mock('./context', () => ({ useAuth: () => auth }))

import { AuthScreen } from './AuthScreen'

beforeEach(() => {
  auth.configurationError = null
  auth.signInWithGoogle.mockReset()
  auth.signInWithPassword.mockReset()
  auth.signUp.mockReset()
})

describe('AuthScreen', () => {
  it('submits password sign-in and returns to the caller', async () => {
    auth.signInWithPassword.mockResolvedValue(undefined)
    const onSuccess = vi.fn()
    render(<AuthScreen onSuccess={onSuccess} />)

    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'person@example.test' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secret-pass' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in', exact: true }))

    await waitFor(() => expect(auth.signInWithPassword).toHaveBeenCalledWith('person@example.test', 'secret-pass'))
    expect(onSuccess).toHaveBeenCalledOnce()
  })

  it('shows the confirmation state when sign-up requires email verification', async () => {
    auth.signUp.mockResolvedValue({ needsEmailConfirmation: true })
    const onSuccess = vi.fn()
    render(<AuthScreen onSuccess={onSuccess} />)

    fireEvent.click(screen.getByRole('button', { name: 'Switch to create account' }))
    expect(screen.getByRole('heading', { name: 'Create your account.' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Switch to create account' })).toHaveAttribute('aria-pressed', 'true')
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'person@example.test' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secret-pass' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create account', exact: true }))

    expect(await screen.findByText(/Check your email/i)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Create your account.' })).toBeInTheDocument()
    expect(onSuccess).not.toHaveBeenCalled()
  })

  it('does not require a screen-transition callback after successful sign-in', async () => {
    auth.signInWithPassword.mockResolvedValue(undefined)
    render(<AuthScreen />)

    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'person@example.test' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secret-pass' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in', exact: true }))

    await waitFor(() => expect(auth.signInWithPassword).toHaveBeenCalled())
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows an inline error when sign-in fails', async () => {
    auth.signInWithPassword.mockRejectedValue(new Error('Invalid credentials'))
    render(<AuthScreen onSuccess={vi.fn()} />)

    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'person@example.test' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secret-pass' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in', exact: true }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid credentials')
  })

  it('disables account actions and labels the loading state while signing in', () => {
    auth.signInWithPassword.mockImplementation(() => new Promise(() => {}))
    render(<AuthScreen onSuccess={vi.fn()} />)

    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'person@example.test' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secret-pass' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in', exact: true }))

    expect(screen.getByRole('button', { name: 'Signing in…' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeDisabled()
  })
})
