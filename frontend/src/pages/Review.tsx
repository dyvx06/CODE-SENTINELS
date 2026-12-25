import Editor from '@monaco-editor/react'
import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError, get, message, post, type Finding, type Fix, type Scan } from '../api'
import FixPanel from '../components/FixPanel'
import Prose from '../components/Prose'
import { editorOptions, monaco } from '../editor'

const MARKER = { high: 'Error', medium: 'Warning', low: 'Info', info: 'Hint' } as const
const sourceName = (source: string) => (source === 'ai' ? 'AI review' : source === 'parser' ? 'parser' : source)

function AiNotice({ scan }: { scan: Scan }) {
  const text = {
    waiting: 'The AI review is waiting to start.',
    running: 'The AI is looking for more bugs and writing explanations. Scanner results are ready now.',
    done: '',
    off: 'The AI review is off.',
    failed: 'The AI review did not finish.',
  }[scan.ai_status]
  if (!text && !scan.ai_note) return null
  return <p className={`notice ${scan.ai_status}`} role="status">{text} {scan.ai_note}</p>
}

export default function Review() {
  const { id } = useParams()
  const [scan, setScan] = useState<Scan>()
  const [error, setError] = useState('')
  const [selected, setSelected] = useState<number | null>(null)
  const [beginner, setBeginner] = useState(() => localStorage.getItem('beginner') === 'yes')
  const [explaining, setExplaining] = useState(false)
  const [ready, setReady] = useState(false)
  const editor = useRef<monaco.editor.IStandaloneCodeEditor | null>(null)

  useEffect(() => {
    let timer = 0
    let stopped = false
    let dropped = false
    setScan(undefined)
    setSelected(null)
    setError('')
    async function load() {
      try {
        const next = await get<Scan>(`/scans/${id}`)
        if (stopped) return
        setScan(next)
        if (dropped) setError('')
        dropped = false
        if (next.status === 'scanning' || ['waiting', 'running'].includes(next.ai_status)) timer = window.setTimeout(load, 1500)
      } catch (e) {
        if (stopped) return
        setError(message(e))
        // A dropped connection can come back, so keep asking.
        dropped = e instanceof ApiError && e.status === 0
        if (dropped) timer = window.setTimeout(load, 1500)
      }
    }
    load()
    return () => { stopped = true; clearTimeout(timer) }
  }, [id])

  const finding = scan?.findings.find((f) => f.id === selected) ?? scan?.findings[0]

  useEffect(() => {
    const model = editor.current?.getModel()
    if (!ready || !scan || !model) return
    monaco.editor.setModelMarkers(model, 'codesentinel', scan.findings.map((f) => ({
      severity: monaco.MarkerSeverity[MARKER[f.severity]],
      message: `${f.title}: ${f.message}`,
      startLineNumber: f.line,
      startColumn: model.getLineFirstNonWhitespaceColumn(f.line) || 1,
      endLineNumber: f.line,
      endColumn: model.getLineMaxColumn(f.line),
    })))
  }, [ready, scan])

  const line = finding?.line
  useEffect(() => {
    if (!ready || !line || !editor.current) return
    const marks = editor.current.createDecorationsCollection([
      { range: new monaco.Range(line, 1, line, 1), options: { isWholeLine: true, className: 'chosen-line', linesDecorationsClassName: 'chosen-gutter' } },
    ])
    editor.current.revealLineInCenterIfOutsideViewport(line)
    return () => marks.clear()
  }, [ready, line, id])

  if (error) return <main className="page"><p className="error" role="alert">{error}</p></main>
  if (!scan) return <main className="page" />

  function update(findingId: number, change: Partial<Finding>) {
    setScan((s) => s && { ...s, findings: s.findings.map((f) => (f.id === findingId ? { ...f, ...change } : f)) })
  }

  async function explain(target: Finding) {
    setExplaining(true)
    try {
      update(target.id, await post<Finding>(`/findings/${target.id}/explain`))
    } catch (e) {
      update(target.id, { why: message(e) })
    }
    setExplaining(false)
  }

  const aiBusy = scan.ai_status === 'waiting' || scan.ai_status === 'running'

  return (
    <main className="page wide">
      <p className="crumbs"><Link to="/">Projects</Link> / <Link to={`/projects/${scan.project_id}`}>{scan.project_name}</Link></p>
      <div className="row">
        <h1>{scan.filename}</h1>
        {scan.status === 'done' && <a className="button secondary right" href={`/api/scans/${scan.id}/report`}>Download report</a>}
      </div>

      {scan.status === 'scanning' && <p className="notice running" role="status">Running the scanners. This takes a few seconds.</p>}
      {scan.status === 'failed' && <p className="error" role="alert">{scan.error}</p>}
      {scan.status === 'done' && <AiNotice scan={scan} />}

      <div className="review">
        <div className="frame">
          <Editor height={Math.min(620, Math.max(240, (scan.code.split('\n').length + 1) * 20))} language={scan.language} theme="sentinel" value={scan.code} path={`scan-${scan.id}`}
            onMount={(e) => { editor.current = e; setReady(true) }}
            options={{ ...editorOptions, readOnly: true, renderValidationDecorations: 'on', renderLineHighlight: 'none', ariaLabel: 'Scanned code' }} />
        </div>

        {scan.status === 'done' && (
          <div className="side">
            <div className="score">
              <b>{scan.score}</b><span>Quality score<small className="muted">out of 100</small></span>
              <label className="switch right">
                <input type="checkbox" checked={beginner} onChange={(e) => { setBeginner(e.target.checked); localStorage.setItem('beginner', e.target.checked ? 'yes' : 'no') }} />
                Beginner mode
              </label>
            </div>
            {!scan.findings.length && <p>{aiBusy ? 'The scanners found no problems.' : 'No problems were found. That does not prove the code is correct.'}</p>}
            <ol className="findings">
              {scan.findings.map((f) => {
                const open = f.id === finding?.id
                const text = beginner ? f.beginner || f.why : f.why
                return (
                  <li key={f.id} className={open ? 'open' : ''}>
                    <button aria-expanded={open} onClick={() => setSelected(f.id)}>
                      <span className={`severity ${f.severity}`}>{f.severity}</span>
                      <span className="title">{f.title}</span>
                      <span className="muted">line {f.line}</span>
                    </button>
                    {open && (
                      <div className="detail">
                        <p className="muted">Found by {sourceName(f.source)}{f.cwe && <>, <a href={`https://cwe.mitre.org/data/definitions/${f.cwe}.html`} target="_blank" rel="noreferrer">CWE-{f.cwe}</a></>}</p>
                        <pre>{f.evidence}</pre>
                        {f.source === 'ai' && <p className="warn">The AI reported this. It can be wrong, so check it yourself.</p>}
                        <Prose text={f.message} />
                        {text ? (
                          <><h4>{beginner ? 'In simple words' : 'Why it matters'}</h4><Prose text={text} />
                            {f.source !== 'parser' && <p className="muted small">Written by the local AI, which can make mistakes.</p>}</>
                        ) : aiBusy ? <p className="muted">An explanation is on its way.</p>
                          : <button className="secondary" disabled={explaining} onClick={() => explain(f)}>{explaining ? 'Explaining…' : 'Explain this'}</button>}
                      </div>
                    )}
                  </li>
                )
              })}
            </ol>
          </div>
        )}
      </div>

      {finding && <FixPanel key={finding.id} scan={scan} finding={finding} onFix={(fix: Fix) => update(finding.id, { fix })} />}

      {scan.functions.length > 0 && (
        <section>
          <h2>Complexity estimates</h2>
          <p className="muted">Time and space are estimated from loops, recursion and built-in calls. Above 10, cyclomatic complexity lowers the score.</p>
          <table>
            <thead><tr><th>Function</th><th>Line</th><th>Length</th><th>Cyclomatic</th><th>Loop depth</th><th>Time</th><th>Space</th></tr></thead>
            <tbody>
              {scan.functions.map((f) => (
                <tr key={`${f.name}-${f.line}`}>
                  <td className="mono">{f.name}</td><td>{f.line}</td><td>{f.lines}</td>
                  <td className={f.cyclomatic > 10 ? 'bad' : ''}>{f.cyclomatic}</td><td>{f.loop_depth}</td><td className="mono">{f.time}</td><td className="mono">{f.space}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </main>
  )
}
