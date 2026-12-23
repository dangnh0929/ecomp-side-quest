import { LoaderCircle, Play, PlugZap } from 'lucide-react'
import type { RunState } from '../lib/run'
import { PRIMARY } from './styles'
import { Notice } from './ui'

export function RunButton({ running, onRun }: { running: boolean; onRun: (() => void) | null }) {
  return (
    <button type="button" onClick={onRun ?? undefined} disabled={running || !onRun} className={`${PRIMARY} whitespace-nowrap`}>
      {running ? <LoaderCircle size={16} strokeWidth={1.5} className="animate-spin" aria-hidden /> : <Play size={16} strokeWidth={1.5} aria-hidden />}
      {running ? 'Replanning…' : 'Run AI reschedule'}
    </button>
  )
}

export function RunErrors({ error }: { error: RunState['error'] }) {
  if (!error) return null
  if (error.status === 501)
    return (
      <Notice tone="info" title="The AI engine is not connected yet" icon={<PlugZap size={18} strokeWidth={1.5} aria-hidden />}>
        The backend answered: “{error.message}”. This view fills in as soon as the engine returns a plan.
      </Notice>
    )
  return (
    <Notice tone="error" title="Reschedule failed" issues={error.issues}>
      {error.message}
    </Notice>
  )
}

export function NoPlan({ day, children }: { day: string; children: string }) {
  return (
    <div className="rounded-xl border border-dashed border-line-strong px-5 py-12 text-center">
      <p className="text-[15px] font-medium">No plan for {day} yet</p>
      <p className="mt-1 text-sm text-ink-2">{children}</p>
    </div>
  )
}
