import { useState } from 'react'
import { useAuth } from './context'

const benefits = [
  { number: '01', title: 'Server-checked compatibility', description: 'Sockets, RAM, form factor, PSU headroom, GPU length, cooler fit and NVMe slots.' },
  { number: '02', title: 'Budget-aware recommendations', description: 'Set a budget and workload and get a complete, compatible build.' },
  { number: '03', title: 'Saved to your account', description: 'Pick up your builds on any device.' },
]

export function AuthScreen({ notice, onSuccess, onCancel }) {
  const { configurationError, signInWithGoogle, signInWithPassword, signUp } = useAuth()
  const [mode, setMode] = useState('sign-in')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const signingUp = mode === 'sign-up'

  function selectMode(nextMode) {
    setMode(nextMode)
    setError('')
    setStatus('')
  }

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setStatus('')
    try {
      if (signingUp) {
        const result = await signUp(email, password)
        if (result.needsEmailConfirmation) setStatus('Check your email to confirm your account')
        else onSuccess?.()
      } else {
        await signInWithPassword(email, password)
        onSuccess?.()
      }
    } catch (caught) {
      setError(caught.message)
    } finally {
      setBusy(false)
    }
  }

  async function google() {
    setBusy(true)
    setError('')
    try {
      await signInWithGoogle()
    } catch (caught) {
      setError(caught.message)
      setBusy(false)
    }
  }

  return (
    <main className="auth-page">
      <aside className="auth-brand-panel" aria-label="Why use SPECS">
        <p className="auth-brand-eyebrow">SPECS / PC builder</p>
        <div className="auth-brand-content">
          <p className="auth-brand-headline">Pick parts.<br /><span>Know they fit.</span></p>
          <div className="auth-benefits">
            {benefits.map((benefit) => (
              <div className="auth-benefit" key={benefit.number}>
                <p>{benefit.number}</p>
                <div><strong>{benefit.title}</strong><span>{benefit.description}</span></div>
              </div>
            ))}
          </div>
        </div>
        <p className="auth-brand-footer">Catalog prices are illustrative, not live retailer prices.</p>
      </aside>

      <section className="auth-form-panel" aria-labelledby="auth-title">
        <div className="auth-form-wrap">
          {onCancel && <button className="auth-back-link" type="button" onClick={onCancel}>← Back to home</button>}
          <p className="public-eyebrow">ACCOUNT / {signingUp ? 'CREATE ACCOUNT' : 'SIGN IN'}</p>
          <h1 id="auth-title">{signingUp ? 'Create your account.' : 'Welcome back.'}</h1>
          <p className="auth-subtitle">{signingUp ? 'Save builds and pick them up on any device.' : 'Sign in to pick up where you left off.'}</p>
          {notice && <p className="auth-status" role="status">{notice}</p>}

          <div className="auth-mode-toggle" aria-label="Account mode">
            <button aria-pressed={!signingUp} aria-label="Switch to sign in" className={!signingUp ? 'active' : ''} disabled={busy} type="button" onClick={() => selectMode('sign-in')}>Sign in</button>
            <button aria-pressed={signingUp} aria-label="Switch to create account" className={signingUp ? 'active' : ''} disabled={busy} type="button" onClick={() => selectMode('sign-up')}>Create account</button>
          </div>

          {configurationError ? <div className="auth-message auth-error" role="alert"><strong>Authentication is unavailable.</strong><p>{configurationError}</p></div> : (
            <form className="auth-form" onSubmit={submit}>
              <div className="auth-field"><label htmlFor="auth-email">Email</label><input id="auth-email" type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} /></div>
              <div className="auth-field"><label htmlFor="auth-password">Password</label><input id="auth-password" type="password" autoComplete={signingUp ? 'new-password' : 'current-password'} minLength="6" required value={password} onChange={(event) => setPassword(event.target.value)} /></div>
              {error && <p className="auth-message auth-error" role="alert">{error}</p>}
              {status && <p className="auth-message auth-status" role="status">{status}</p>}
              <button className="public-primary auth-primary" type="submit" disabled={busy}>{busy ? signingUp ? 'Creating account…' : 'Signing in…' : signingUp ? 'Create account' : 'Sign in'}</button>
              <div className="auth-divider" aria-hidden="true"><span>or</span></div>
              <button className="auth-google-button" type="button" disabled={busy} onClick={google}>Continue with Google</button>
              <p className="auth-privacy-note">Your saved builds are private to your account.</p>
            </form>
          )}
        </div>
      </section>
    </main>
  )
}
