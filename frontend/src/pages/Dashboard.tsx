import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { get, message, post, type ScanSummary } from '../api'
import Counts from '../components/Counts'

interface ProjectRow { id: number; name: string; scans: number; latest: ScanSummary | null }

export default function Dashboard() {
  const navigate = useNavigate()
  const [projects, setProjects] = useState<ProjectRow[]>()
  const [name, setName] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    get<ProjectRow[]>('/projects').then(setProjects, (e) => setError(message(e)))
  }, [])

  async function create(event: React.FormEvent) {
    event.preventDefault()
    try {
      navigate(`/projects/${(await post<{ id: number }>('/projects', { name })).id}`)
    } catch (e) {
      setError(message(e))
    }
  }

  return (
    <main className="page">
      <h1>Projects</h1>
      <form className="row" onSubmit={create}>
        <input aria-label="Project name" placeholder="New project name" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} required />
        <button disabled={!name.trim()}>Create project</button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {projects?.length === 0 && <p className="muted">A project groups the scans of related files. Create one to scan your first file.</p>}
      {!!projects?.length && (
        <table>
          <thead><tr><th>Project</th><th>Scans</th><th>Latest file</th><th>Score</th><th>Findings</th></tr></thead>
          <tbody>
            {projects.map((p) => (
              <tr key={p.id}>
                <td><Link to={`/projects/${p.id}`}>{p.name}</Link></td>
                <td>{p.scans}</td>
                <td>{p.latest ? <Link to={`/scans/${p.latest.id}`}>{p.latest.filename}</Link> : '–'}</td>
                <td>{p.latest?.score ?? '–'}</td>
                <td>{p.latest?.status === 'done' ? <Counts counts={p.latest.counts} /> : '–'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  )
}
