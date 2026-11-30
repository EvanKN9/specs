import { useState } from 'react'
import App from './App.jsx'
import { AuthScreen } from './auth/AuthScreen.jsx'
import { useAuth } from './auth/context'
import { LandingPage } from './LandingPage.jsx'

function LoadingScreen() {
  return <main className="page-frame"><section className="generating-state"><p className="eyebrow">Account</p><h2>Loading your session…</h2></section></main>
}

export default function AppShell() {
  const { loading, sessionExpired, user } = useAuth()
  const [signedOutView, setSignedOutView] = useState('landing')

  if (loading) return <LoadingScreen />
  if (user) return <App key={user.id} onSignedOut={() => setSignedOutView('landing')} />
  if (signedOutView === 'auth') return <AuthScreen onSuccess={() => setSignedOutView('landing')} onCancel={() => setSignedOutView('landing')} />
  return <LandingPage notice={sessionExpired ? 'Your session expired. Please sign in again.' : null} onContinue={() => setSignedOutView('auth')} onSignIn={() => setSignedOutView('auth')} />
}
