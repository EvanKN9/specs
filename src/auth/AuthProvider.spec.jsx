import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

const mockSupabase = vi.hoisted(() => ({
  auth: {
    getSession: vi.fn(),
    onAuthStateChange: vi.fn(),
    signInWithPassword: vi.fn(),
    signUp: vi.fn(),
    signInWithOAuth: vi.fn(),
    signOut: vi.fn(),
  },
}))

vi.mock('../lib/supabase', () => ({ supabase: mockSupabase, supabaseConfigurationError: null }))

import { AuthProvider } from './AuthProvider'
import { useAuth } from './context'

function Consumer() {
  const { loading, user } = useAuth()
  return <span>{loading ? 'loading' : user?.email || 'signed-out'}</span>
}

describe('AuthProvider', () => {
  it('loads the existing Supabase session and subscribes to auth changes', async () => {
    mockSupabase.auth.getSession.mockResolvedValue({ data: { session: { user: { id: 'user-1', email: 'person@example.test' } } }, error: null })
    mockSupabase.auth.onAuthStateChange.mockReturnValue({ data: { subscription: { unsubscribe: vi.fn() } } })

    render(<AuthProvider><Consumer /></AuthProvider>)

    expect(await screen.findByText('person@example.test')).toBeInTheDocument()
    expect(mockSupabase.auth.onAuthStateChange).toHaveBeenCalledOnce()
  })
})
