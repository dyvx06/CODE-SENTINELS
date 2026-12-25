import Editor, { DiffEditor } from '@monaco-editor/react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { message, post, type Finding, type Fix, type Scan, type TestResult } from '../api'
import { editorOptions } from '../editor'
import Prose from './Prose'

type Step = 'fix' | 'tests' | 'run' | 'accept'

function verdict(original: TestResult, fixed: TestResult): [string, string] {
  if (fixed.status !== 'passed') return ['bad', 'The fix does not pass these tests. Read the output, then correct the tests or reject the fix.']
  if (original.status === 'passed') return ['warn', 'Both versions pass, so these tests do not show the problem. Add a test with the input that fails.']
  if (original.status === 'error') return ['good', 'The original code stops with an error. The fix passes the tests.']
  return ['good', 'The original code fails these tests and the fix passes them.']
}

function Result({ title, result }: { title: string; result: TestResult }) {
  const summary = { passed: 'Passed', failed: 'Failed', error: 'Stopped with an error', timeout: 'Timed out' }[result.status]
  return (
    <div className="result">
      <h4>{title}</h4>
      <p className={result.status === 'passed' ? 'good' : 'bad'}>
        {summary}{['passed', 'failed'].includes(result.status) && `: ${result.passed} passed, ${result.failed} failed`}
      </p>
      <details><summary>Output</summary><pre>{result.output}</pre></details>
    </div>
  )
}

export default function FixPanel({ scan, finding, onFix }: { scan: Scan; finding: Finding; onFix: (fix: Fix) => void }) {
  const navigate = useNavigate()
  const fix = finding.fix
  const [busy, setBusy] = useState<Step | null>(null)
  const [error, setError] = useState('')
  const [tests, setTests] = useState(fix?.tests ?? '')
  const lines = scan.code.split('\n').length
  const wide = window.innerWidth > 860
  const height = Math.min(520, Math.max(160, (lines + 4) * 19))

  async function run(step: Step, action: () => Promise<void>) {
    setBusy(step)
    setError('')
    try {
      await action()
    } catch (e) {
      setError(message(e))
    }
    setBusy(null)
  }

  const suggest = () => run('fix', async () => {
    const created = await post<Fix>(`/findings/${finding.id}/fix`)
    setTests('')
    onFix(created)
  })
  const draft = () => run('tests', async () => {
    const updated = await post<Fix>(`/fixes/${fix!.id}/tests`)
    setTests(updated.tests)
    onFix(updated)
  })
  const execute = () => run('run', async () => onFix(await post<Fix>(`/fixes/${fix!.id}/run`, { tests })))
  const accept = () => run('accept', async () => navigate(`/scans/${(await post<Scan>(`/fixes/${fix!.id}/accept`)).id}`))

  // Results only describe the tests that produced them.
  const results = fix?.results && tests === fix.tests ? fix.results : null
  const [tone, text] = results ? verdict(results.original, results.fixed) : ['', '']

  return (
    <section className="fix">
      <h2>Fix: {finding.title.toLowerCase()} on line {finding.line}</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {!fix && (
        <div className="row">
          <button onClick={suggest} disabled={!!busy}>{busy === 'fix' ? 'Writing a fix…' : 'Suggest a fix'}</button>
          <span className="muted">{busy === 'fix' ? 'The local model can take up to a minute.' : 'Nothing changes until you accept it.'}</span>
        </div>
      )}
      {fix && (
        <>
          <Prose text={fix.rationale} />
          <ul className="checks">
            {fix.resolved === true && <li className="good">The scanners no longer report this problem.</li>}
            {fix.resolved === false && <li className="bad">The scanners still report this problem.</li>}
            {fix.resolved === null && <li className="warn">The AI found this problem, so the scanners cannot confirm the fix. Test it.</li>}
            {fix.new_findings.length > 0 && <li className="bad">The fix adds: {fix.new_findings.join(', ')}.</li>}
          </ul>
          {wide && <div className="labels"><span>Original</span><span>Suggested</span></div>}
          <div className="frame">
            <DiffEditor key={fix.id} height={height} language={scan.language} theme="sentinel" original={scan.code} modified={fix.code}
              // The wrapper otherwise disposes the texts before the editor that shows them, which is an error.
              keepCurrentOriginalModel keepCurrentModifiedModel
              options={{ ...editorOptions, readOnly: true, renderSideBySide: wide, useInlineViewWhenSpaceIsLimited: false, renderOverviewRuler: false }} />
          </div>

          {scan.language === 'python' ? (
            <>
              <h3>Test the fix</h3>
              <p className="muted">Check that each expected value is right before you run them. Both versions run in a container with no network and a 10 second limit.</p>
              <div className="frame">
                <Editor height={230} language="python" theme="sentinel" value={tests} onChange={(v) => setTests(v ?? '')}
                  options={{ ...editorOptions, ariaLabel: 'Tests', placeholder: 'Draft tests with AI, or write your own: from solution import …' }} />
              </div>
              <div className="row">
                <button className="secondary" onClick={draft} disabled={!!busy}>{busy === 'tests' ? 'Drafting…' : 'Draft tests with AI'}</button>
                <button onClick={execute} disabled={!!busy || !tests.trim()}>{busy === 'run' ? 'Running…' : 'Approve and run tests'}</button>
              </div>
              {results && (
                <>
                  <p className={`verdict ${tone}`} role="status">{text}</p>
                  <div className="results">
                    <Result title="Original code" result={results.original} />
                    <Result title="Suggested fix" result={results.fixed} />
                  </div>
                </>
              )}
            </>
          ) : (
            <p className="muted">Tests run for Python only. Check this fix yourself before you accept it.</p>
          )}

          <div className="row accept">
            {fix.accepted_scan_id ? (
              <button className="secondary" onClick={() => navigate(`/scans/${fix.accepted_scan_id}`)}>Open the accepted version</button>
            ) : (
              <>
                <button onClick={accept} disabled={!!busy}>{busy === 'accept' ? 'Accepting…' : 'Accept fix and scan again'}</button>
                <span className="muted">{tone === 'good' ? 'Your tests support this fix.' : 'This fix has not been validated by a test.'}</span>
              </>
            )}
          </div>
        </>
      )}
    </section>
  )
}
