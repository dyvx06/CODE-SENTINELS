export type Severity = 'high' | 'medium' | 'low' | 'info'

export interface TestResult {
  status: 'passed' | 'failed' | 'error' | 'timeout'
  passed: number
  failed: number
  output: string
}

export interface Fix {
  id: number
  code: string
  rationale: string
  resolved: boolean | null
  new_findings: string[]
  tests: string
  results: { original: TestResult; fixed: TestResult } | null
  accepted_scan_id: number | null
}

export interface Finding {
  id: number
  source: string
  title: string
  severity: Severity
  category: string
  line: number
  message: string
  evidence: string
  cwe: number | null
  why: string
  beginner: string
  fix: Fix | null
}

export interface FunctionMetrics {
  name: string
  line: number
  lines: number
  cyclomatic: number
  loop_depth: number
  time: string
  space: string
}

export interface ScanSummary {
  id: number
  project_id: number
  filename: string
  language: 'python' | 'javascript'
  status: 'scanning' | 'done' | 'failed'
  score: number | null
  ai_status: 'waiting' | 'running' | 'done' | 'off' | 'failed'
  created_at: string
  counts: Record<Severity, number>
}

export interface Scan extends ScanSummary {
  project_name: string
  code: string
  error: string
  ai_note: string
  functions: FunctionMetrics[]
  findings: Finding[]
}

export interface Status {
  ai: { ready: boolean; note: string }
  sandbox: { ready: boolean; note: string }
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'CodeSentinel is not running. Start it again.')
  }
  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = data?.detail
    throw new ApiError(response.status, typeof detail === 'string' ? detail : detail?.[0]?.msg ?? 'Something went wrong. Try again.')
  }
  return data
}

export const get = <T,>(path: string) => request<T>('GET', path)
export const post = <T,>(path: string, body?: unknown) => request<T>('POST', path, body)
export const message = (error: unknown) => (error instanceof Error ? error.message : String(error))
