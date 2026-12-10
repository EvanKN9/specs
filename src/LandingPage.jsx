const compatibilityRows = [
  'CPU', 'Motherboard', 'Memory', 'GPU', 'Storage', 'PSU', 'Case', 'CPU cooler',
]

const steps = [
  { number: '01', title: 'Set your budget and workload', description: 'Or pick parts yourself in the manual builder.' },
  { number: '02', title: 'Review a compatible build', description: 'Sockets, RAM, form factor, PSU headroom, GPU length, cooler fit and NVMe slots are all checked.' },
  { number: '03', title: 'Save it to your account', description: 'Compare builds and pick them up on any device.' },
]

export function LandingPage({ notice, onContinue, onSignIn }) {
  return (
    <main className="public-landing">
      <header className="landing-bar">
        <span className="landing-wordmark">SPECS</span>
        <button className="landing-sign-in" type="button" onClick={onSignIn}>Sign in</button>
      </header>

      <section className="landing-hero" aria-labelledby="landing-title">
        <div className="landing-copy">
          <p className="public-eyebrow">PC configuration, made legible</p>
          <h1 id="landing-title">Build from<br />what matters.</h1>
          <p className="landing-description">SPECS helps you plan a compatible PC around your budget and the work you want it to do.</p>
          {notice && <p className="landing-session-notice" role="alert">{notice}</p>}
          <button className="public-primary" type="button" onClick={onContinue}>
            Get started <span aria-hidden="true">→</span>
          </button>
          <p className="landing-account-note">Already have an account? <button type="button" onClick={onSignIn}>Sign in</button></p>
        </div>

        <aside className="compatibility-illustration" aria-label="Example compatibility check">
          <p className="compatibility-eyebrow">Example compatibility check</p>
          <div className="compatibility-list">
            {compatibilityRows.map((category) => (
              <div className="compatibility-row" key={category}>
                <span>{category}</span>
                <strong><span className="compatibility-check" aria-hidden="true">✓</span> Compatible</strong>
              </div>
            ))}
          </div>
          <p className="compatibility-note">Compatibility is checked on the server.</p>
        </aside>
      </section>

      <section className="landing-steps" aria-label="How SPECS works">
        {steps.map((step) => (
          <article className="landing-step" key={step.number}>
            <p className="landing-step-number">{step.number}</p>
            <h2>{step.title}</h2>
            <p>{step.description}</p>
          </article>
        ))}
      </section>

      <footer className="landing-footer">Catalog prices are illustrative, not live retailer prices.</footer>
    </main>
  )
}
