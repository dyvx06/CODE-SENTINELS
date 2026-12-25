import Editor from '@monaco-editor/react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { get, message, post, type Scan, type ScanSummary } from '../api'
import Counts from '../components/Counts'
import QualityChart from '../components/QualityChart'
import { editorOptions } from '../editor'

const EXAMPLE = `def average(values):
    total = sum(values)
    return total / len(values)

average([])
`

export default function Project() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [project, setProject] = useState<{ name: string; scans: ScanSummary[] }>()
  const [filename, setFilename] = useState('')
  const [code, setCode] = useState('')
  const [link, setLink] = useState('')
  const [files, setFiles] = useState<string[]>()
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    get<{ name: string; scans: ScanSummary[] }>(`/projects/${id}`).then(setProject, (e) => setError(message(e)))
  }, [id])

  async function run(step: string, action: () => Promise<void>) {
    setBusy(step)
    setError('')
    try {
      await action()
    } catch (e) {
      setError(message(e))
    }
    setBusy('')
  }

  const upload = (file?: File) => file && run('upload', async () => {
    if (file.size > 100_000) throw new Error('The file is larger than 100 KB.')
    setCode(await file.text())
    setFilename(file.name)
  })
  const listFiles = () => run('list', async () => setFiles((await post<{ files: string[] }>('/github/files', { url: link })).files))
  const loadFile = (path: string) => run('load', async () => {
    const file = await post<{ filename: string; code: string }>('/github/file', { url: link, path })
    setCode(file.code)
    setFilename(file.filename)
  })
  const scan = () => run('scan', async () => navigate(`/scans/${(await post<Scan>(`/projects/${id}/scans`, { filename, code })).id}`))

  if (!project) return <main className="page">{error && <p className="error" role="alert">{error}</p>}</main>
  const language = /\.(js|jsx|mjs|cjs)$/i.test(filename) ? 'javascript' : 'python'

  return (
    <main className="page">
      <p className="crumbs"><Link to="/">Projects</Link></p>
      <h1>{project.name}</h1>

      <section>
        <h2>Scan a file</h2>
        <div className="sources">
          <label className="button secondary">
            Upload a file
            <input type="file" accept=".py,.js,.jsx,.mjs,.cjs" onChange={(e) => { upload(e.target.files?.[0]); e.target.value = '' }} />
          </label>
          <button className="secondary" onClick={() => { setCode(EXAMPLE); setFilename('average.py') }}>Use the example</button>
          <form className="row" onSubmit={(e) => { e.preventDefault(); listFiles() }}>
            <input aria-label="Public GitHub link" placeholder="https://github.com/owner/repository" value={link} onChange={(e) => { setLink(e.target.value); setFiles(undefined) }} />
            <button className="secondary" disabled={!link.trim() || !!busy}>{busy === 'list' ? 'Loading…' : 'List files'}</button>
          </form>
          {files && (files.length ? (
            <select aria-label="File from GitHub" defaultValue="" onChange={(e) => loadFile(e.target.value)}>
              <option value="" disabled>Choose one of {files.length} files</option>
              {files.map((f) => <option key={f}>{f}</option>)}
            </select>
          ) : <span className="muted">No Python or JavaScript files under 100 KB there.</span>)}
        </div>
        <div className="frame">
          <Editor height={300} language={language} theme="sentinel" value={code} onChange={(v) => setCode(v ?? '')}
            options={{ ...editorOptions, ariaLabel: 'Code to scan', placeholder: 'Paste Python or JavaScript code here' }} />
        </div>
        <div className="row">
          <input aria-label="File name" placeholder="File name (optional)" value={filename} onChange={(e) => setFilename(e.target.value)} maxLength={200} />
          <button onClick={scan} disabled={!code.trim() || !!busy}>{busy === 'scan' ? 'Starting…' : 'Scan code'}</button>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
      </section>

      <QualityChart scans={project.scans} />

      {project.scans.length > 0 && (
        <section>
          <h2>Scan history</h2>
          <table>
            <thead><tr><th>File</th><th>Scanned</th><th>Score</th><th>Findings</th></tr></thead>
            <tbody>
              {[...project.scans].reverse().map((s) => (
                <tr key={s.id}>
                  <td><Link to={`/scans/${s.id}`}>{s.filename}</Link></td>
                  <td>{new Date(s.created_at).toLocaleString()}</td>
                  <td>{s.score ?? '–'}</td>
                  <td>{s.status === 'done' ? <Counts counts={s.counts} /> : s.status === 'failed' ? 'Scan failed' : 'Scanning…'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </main>
  )
}
