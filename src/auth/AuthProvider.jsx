import { useEffect, useMemo, useState } from 'react'
import { setTokenProvider, setUnauthorizedHandler } from '../api/client'
import { supabase, supabaseConfigurationError } from '../lib/supabase'
import { AuthContext } from './context'

const OAUTH_RETURN_KEY = 'specs-oauth-return'

function authFailure(message) {
  return new Error(message || 'Authentication could not be completed.')
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(() => Boolean(supabase))
  const [authEvent, setAuthEvent] = useState(null)
  const [sessionExpired, setSessionExpired] = useState(false)

  useEffect(() => {
    if (!supabase) {
      return undefined
    }
    let active = true
    supabase.auth.getSession().then(({ data, error }) => {
      if (!active) return
      if (error) setUser(null)
      else setUser(data.session?.user || null)
      setAuthEvent('INITIAL_SESSION')
      setLoading(false)
    }).catch(() => {
      if (active) {
        setUser(null)
        setAuthEvent('INITIAL_SESSION')
        setLoading(false)
      }
    })
    const { data: listener } = supabase.auth.onAuthStateChange((event, session) => {
      setUser(session?.user || null)
      setAuthEvent(event)
      if (session?.user) setSessionExpired(false)
      setLoading(false)
    })
    return () => {
      active = false
      listener.subscription.unsubscribe()
    }
  }, [])

  useEffect(() => {
    setTokenProvider(async () => {
      if (!supabase) return null
      const { data } = await supabase.auth.getSession()
      return data.session?.access_token || null
    })
    setUnauthorizedHandler(() => {
      setSessionExpired(true)
      if (supabase) void supabase.auth.signOut()
    })
    return () => {
      setTokenProvider(null)
      setUnauthorizedHandler(null)
    }
  }, [])

  const value = useMemo(() => ({
    user,
    loading,
    authEvent,
    sessionExpired,
    configurationError: supabaseConfigurationError,
    async signInWithPassword(email, password) {
      if (!supabase) throw authFailure(supabaseConfigurationError)
      const { error } = await supabase.auth.signInWithPassword({ email, password })
      if (error) throw authFailure(error.message)
    },
    async signUp(email, password) {
      if (!supabase) throw authFailure(supabaseConfigurationError)
      const { data, error } = await supabase.auth.signUp({ email, password })
      if (error) throw authFailure(error.message)
      return { needsEmailConfirmation: !data.session }
    },
    async signInWithGoogle() {
      if (!supabase) throw authFailure(supabaseConfigurationError)
      window.sessionStorage.setItem(OAUTH_RETURN_KEY, 'app')
      const { error } = await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: { redirectTo: window.location.origin },
      })
      if (error) throw authFailure(error.message)
    },
    async signOut() {
      if (!supabase) return
      const { error } = await supabase.auth.signOut()
      if (error) throw authFailure(error.message)
      setSessionExpired(false)
    },
  }), [authEvent, loading, sessionExpired, user])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
