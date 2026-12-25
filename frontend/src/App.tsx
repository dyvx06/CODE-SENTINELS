import { useEffect, useState } from 'react'
import { Link, Navigate, Route, Routes } from 'react-router-dom'
import { ApiError, get, message, post } from './api'
import StatusBar from './components/StatusBar'
import Dashboard from './pages/Dashboard'
import Login from './pages/Login'
import Project from './pages/Project'
import Review from './pages/Review'

export default function App() {
  const [email, setEmail] = useState<string | null>()
  const [error, setError] = useState('')

  useEffect(() => {
    get<{ email: string }>('/auth/me')
      .then((user) => setEmail(user.email))
      .catch((e) => (e instanceof ApiError && e.status === 401 ? setEmail(null) : setError(message(e))))
  }, [])

  if (error) return <p className="page error" role="alert">{error}</p>
  if (email === undefined) return null
  if (email === null) return <Login onLogin={setEmail} />

  async function signOut() {
    await post('/auth/logout')
    setEmail(null)
  }

  return (
    <>
      <header className="top">
        <Link to="/" className="brand">
          <img src="/favicon.svg" alt="" width="26" height="26" /> CodeSentinel AI
        </Link>
        <StatusBar />
        <span className="muted email">{email}</span>
        <button className="quiet" onClick={signOut}>Sign out</button>
      </header>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/projects/:id" element={<Project />} />
        <Route path="/scans/:id" element={<Review />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  )
}
