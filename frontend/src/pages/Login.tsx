import { useState } from 'react'
import { message, post } from '../api'

/** The example from the Project page, marked the way the app marks it. */
function MarkedPaper() {
  return (
    <div className="sheet" role="img" aria-label="A short Python function with line 3 highlighted. A note says an empty list crashes it. The mark is 93.">
      <div className="name"><b>average.py</b><span>1 problem</span></div>
      <ol>
        <li>def average(values):</li>
        <li>{'    total = sum(values)'}</li>
        <li>{'    '}<mark>return total / len(values)</mark></li>
        <li> </li>
        <li>average([])</li>
      </ol>
      <span className="pen note">an empty list<br />crashes this</span>
      <span className="pen grade">
        93
        <svg viewBox="0 0 92 70" aria-hidden="true"><path d="M70 9C44-2 8 8 5 34c-3 24 28 33 50 29 24-4 36-22 30-38C80 11 58 4 34 9" /></svg>
      </span>
    </div>
  )
}

export default function Login({ onLogin }: { onLogin: (email: string) => void }) {
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      const body = { email: form.get('email'), password: form.get('password') }
      onLogin((await post<{ email: string }>(creating ? '/auth/register' : '/auth/login', body)).email)
    } catch (e) {
      setError(message(e))
      setBusy(false)
    }
  }

  return (
    <main className="login">
      <div className="cover">
        <div>
          <h1>CodeSentinel AI</h1>
          <p>Finds mistakes in your Python and JavaScript, explains them and tests the fix. Your code stays on this computer.</p>
        </div>
        <MarkedPaper />
      </div>
      <form onSubmit={submit}>
        <h2>{creating ? 'Create an account' : 'Sign in'}</h2>
        <label>Email<input name="email" type="email" autoComplete="email" required /></label>
        <label>Password<input name="password" type="password" minLength={creating ? 8 : undefined} autoComplete={creating ? 'new-password' : 'current-password'} required /></label>
        {creating && <p className="muted">Use at least 8 characters.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <button disabled={busy}>{creating ? 'Create account' : 'Sign in'}</button>
        <button type="button" className="quiet" onClick={() => { setCreating(!creating); setError('') }}>
          {creating ? 'I already have an account' : 'Create an account'}
        </button>
      </form>
    </main>
  )
}
