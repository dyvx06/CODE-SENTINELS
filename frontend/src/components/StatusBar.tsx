import { useEffect, useState } from 'react'
import { get, type Status } from '../api'

export default function StatusBar() {
  const [status, setStatus] = useState<Status | null>(null)

  useEffect(() => {
    const load = () => get<Status>('/status').then(setStatus, () => setStatus(null))
    load()
    const timer = setInterval(load, 15000)
    return () => clearInterval(timer)
  }, [])

  if (!status) return <div className="status" />
  return (
    <div className="status">
      <span className={status.ai.ready ? 'on' : 'off'}>{status.ai.ready ? `AI ready: ${status.ai.note}` : `AI off: ${status.ai.note}`}</span>
      <span className={status.sandbox.ready ? 'on' : 'off'}>{status.sandbox.ready ? 'Test sandbox ready' : `Tests off: ${status.sandbox.note}`}</span>
    </div>
  )
}
