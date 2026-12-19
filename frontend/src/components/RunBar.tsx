import { LoaderCircle, Play, PlugZap } from 'lucide-react'
import type { RunState } from '../lib/run'
import { PRIMARY } from './styles'
import { Notice } from './ui'

export function RunBar({ runs, whatIfs, onRun }: { runs: RunState; whatIfs: number; onRun: (() => void) | null }) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-line bg-surface px-5 py-3">
        <button type="button" onClick={onRun ?? undefined} disabled={runs.running || !onRun} className={PRIMARY}>
          {runs.running ? <LoaderCircle size={16} strokeWidth={1.5} className="animate-spin" aria-hidden /> : <Play size={16} strokeWidth={1.5} aria-hidden />}
          {runs.running ? 'Replanning…' : 'Run AI reschedule'}
        </button>
        <span className="text-sm text-ink-2">
          {whatIfs === 0 ? 'No what-if overrides' : `${whatIfs} what-if override${whatIfs === 1 ? '' : 's'}`}
        </span>
        {runs.latest && (
          <span className="ml-auto font-mono text-xs text-ink-3">last plan solved in {runs.latest.result.solver_runtime_sec.toFixed(1)} s</span>
        )}
      </div>
      {runs.error?.status === 501 && (
        <Notice tone="info" title="The AI engine is not connected yet" icon={<PlugZap size={18} strokeWidth={1.5} aria-hidden />}>
          The backend answered: “{runs.error.message}”. This view fills in as soon as the engine returns a plan.
        </Notice>
      )}
      {runs.error && runs.error.status !== 501 && (
        <Notice tone="error" title="Reschedule failed" issues={runs.error.issues}>
          {runs.error.message}
        </Notice>
      )}
    </div>
  )
}
