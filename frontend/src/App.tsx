import { CalendarDays, ChartGantt, ChevronDown, ChevronLeft, ChevronRight, Handshake, LayoutDashboard, PackageSearch, ReceiptText } from 'lucide-react'
import { useEffect, useState, useSyncExternalStore } from 'react'
import { api, asApiError, type ApiError, type DailySummary } from './api/client'
import { Horizon } from './components/Horizon'
import { RunButton, RunErrors } from './components/Run'
import { Notice } from './components/ui'
import { addDays, daysBetween, weekday } from './lib/dates'
import { IDLE, type RunState } from './lib/run'
import { NO_WHAT_IFS, pruneWhatIf, whatIfCount, type WhatIf as WhatIfs } from './lib/whatIf'
import { DailyFeed } from './views/DailyFeed'
import { Overview } from './views/Overview'
import { Report } from './views/Report'
import { Schedule } from './views/Schedule'
import { WhatIf } from './views/WhatIf'

const VIEWS = [
  { id: 'overview', nav: 'Overview', Icon: LayoutDashboard, subtitle: 'Late material, the orders it puts at risk, and what replanning costs' },
  { id: 'feed', nav: 'Materials and orders', Icon: PackageSearch, subtitle: 'SAP orders received and material delays, as known on the current day' },
  { id: 'schedule', nav: 'Production Gantt', Icon: ChartGantt, subtitle: 'AI replanning of the production lines from the current day' },
  { id: 'what-if', nav: 'Negotiation', Icon: Handshake, subtitle: 'Test deadline extensions, material delays and priority weights against the plan' },
  { id: 'report', nav: 'Cost comparison', Icon: ReceiptText, subtitle: 'The legacy SAP plan against the AI plan options' },
] as const

function Mark() {
  return (
    <svg viewBox="0 0 24 24" className="size-6 shrink-0" aria-hidden>
      <rect width="24" height="24" rx="6" className="fill-ink" />
      <rect x="5" y="6.5" width="9" height="3" rx="1.5" className="fill-white" />
      <rect x="9" y="10.5" width="10" height="3" rx="1.5" className="fill-accent-soft" />
      <rect x="7" y="14.5" width="7" height="3" rx="1.5" className="fill-white/60" />
    </svg>
  )
}

const onHashChange = (callback: () => void) => {
  window.addEventListener('hashchange', callback)
  return () => window.removeEventListener('hashchange', callback)
}

interface Loaded {
  key: string
  summary: DailySummary | null
  error: ApiError | null
}

const STEP = 'grid h-full w-9 place-items-center text-ink-2 transition-colors duration-150 hover:bg-canvas hover:text-ink disabled:pointer-events-none disabled:text-ink-3/40'

export default function App() {
  const hash = useSyncExternalStore(onHashChange, () => window.location.hash)
  const view = VIEWS.find((v) => `#/${v.id}` === hash) ?? VIEWS[0]

  const [scenarios, setScenarios] = useState<string[] | null>(null)
  const [scenariosError, setScenariosError] = useState<ApiError | null>(null)
  const [scenario, setScenario] = useState('')
  const [requestedDay, setRequestedDay] = useState<string>()
  const [draftDay, setDraftDay] = useState('')
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [whatIf, setWhatIf] = useState<WhatIfs>(NO_WHAT_IFS)
  const [runs, setRuns] = useState<RunState>(IDLE)

  useEffect(() => {
    api
      .scenarios()
      .then((list) => {
        setScenarios(list)
        setScenario(list[0] ?? '')
      })
      .catch((error) => setScenariosError(asApiError(error)))
  }, [])

  const key = `${scenario}|${requestedDay ?? ''}`
  useEffect(() => {
    if (!scenario) return
    let stale = false
    api
      .dailySummary(scenario, requestedDay)
      .then((summary) => {
        if (stale) return
        setLoaded({ key, summary, error: null })
        setWhatIf((current) => pruneWhatIf(current, summary))
      })
      .catch((error) => {
        if (!stale) setLoaded((previous) => ({ key, summary: previous?.summary ?? null, error: asApiError(error) }))
      })
    return () => {
      stale = true
    }
  }, [scenario, requestedDay, key])

  const lastGood = loaded?.summary ?? null
  const loading = Boolean(scenario) && loaded?.key !== key
  const loadError = loading ? null : (loaded?.error ?? null)
  const summary = loadError ? null : lastGood
  const firstDay = lastGood?.planning_start_date ?? ''
  const lastDay = lastGood ? addDays(firstDay, lastGood.horizon_days - 1) : ''
  const pickedDay = requestedDay ?? lastGood?.current_day ?? ''
  const inHorizon = (value: string) => value >= firstDay && value <= lastDay

  const chooseScenario = (next: string) => {
    setScenario(next)
    setRequestedDay(undefined)
    setDraftDay('')
    setLoaded(null)
    setWhatIf(NO_WHAT_IFS)
    setRuns(IDLE)
  }

  const chooseDay = (next: string) => {
    setDraftDay(next)
    if (!lastGood || !inHorizon(next) || next === pickedDay) return
    setRequestedDay(next)
    setRuns(IDLE)
  }

  const reschedule = async () => {
    if (!summary) return
    const request = { current_day: summary.current_day, ...whatIf }
    setRuns((current) => ({ ...current, running: true, error: null }))
    try {
      const result = await api.reschedule(scenario, request)
      setRuns((current) => ({ latest: { request, result }, previous: current.latest, error: null, running: false }))
    } catch (error) {
      setRuns((current) => ({ ...current, running: false, error: asApiError(error) }))
    }
  }

  const draftOutOfRange = Boolean(lastGood && draftDay && !inHorizon(draftDay))
  const onRun = loading || draftOutOfRange ? null : reschedule
  const whatIfs = whatIfCount(whatIf)

  const latePoCount = lastGood?.inbound_pos.filter((po) => po.delay_days > 0).length ?? 0
  const lateArrivals = new Map<string, string[]>()
  for (const po of lastGood?.inbound_pos ?? []) {
    if (po.delay_days > 0) lateArrivals.set(po.eta_day, [...(lateArrivals.get(po.eta_day) ?? []), po.po_id])
  }

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      <aside className="flex shrink-0 flex-col border-b border-line bg-surface lg:sticky lg:top-0 lg:h-screen lg:w-64 lg:border-r lg:border-b-0">
        <div className="flex h-16 items-center gap-2.5 px-5">
          <Mark />
          <span className="text-[15px] font-semibold">ODM Replanning Console</span>
        </div>

        <div className="px-3 lg:pt-2">
          <label htmlFor="scenario" className="block px-2.5 pb-2 text-xs text-ink-3">
            Scenario
          </label>
          <div className="relative">
            <select
              id="scenario"
              className="h-9 w-full appearance-none rounded-lg border border-line-strong bg-surface pr-8 pl-2.5 font-mono text-[13px] transition-colors duration-150 hover:border-ink-3 disabled:opacity-50"
              value={scenario}
              disabled={runs.running || !scenarios?.length}
              onChange={(e) => chooseScenario(e.target.value)}
            >
              {scenarios?.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
            <ChevronDown size={16} strokeWidth={1.5} className="pointer-events-none absolute top-2.5 right-2.5 text-ink-3" aria-hidden />
          </div>
        </div>

        <nav className="flex gap-0.5 overflow-x-auto px-3 py-3 lg:mt-5 lg:flex-col lg:py-0">
          <p className="hidden px-2.5 pb-2 text-xs text-ink-3 lg:block">Views</p>
          {VIEWS.map((v) => (
            <a
              key={v.id}
              href={`#/${v.id}`}
              aria-current={v.id === view.id ? 'page' : undefined}
              className={`flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-sm whitespace-nowrap transition-colors duration-150 ${v.id === view.id ? 'bg-accent-soft font-medium text-ink' : 'text-ink-2 hover:bg-canvas hover:text-ink'}`}
            >
              <v.Icon size={16} strokeWidth={1.5} className={v.id === view.id ? 'text-accent' : 'text-ink-3'} aria-hidden />
              {v.nav}
              {v.id === 'feed' && latePoCount > 0 && (
                <span title={`${latePoCount} late POs`} className="ml-auto font-mono text-xs text-warn">
                  {latePoCount}
                </span>
              )}
              {v.id === 'what-if' && whatIfs > 0 && <span className="ml-auto font-mono text-xs text-ink-3">{whatIfs}</span>}
            </a>
          ))}
        </nav>

        <p className="mt-auto hidden px-5 py-5 text-xs leading-4 text-ink-3 lg:block">
          Demo data: a publicly calibrated synthetic TV ODM dataset, per the ecomp2027 rules. Every record is synthetic and
          contains no real company data.
        </p>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="border-b border-line bg-surface">
          <div className="mx-auto max-w-[1520px] px-4 pt-6 pb-4 sm:px-8">
            <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
              <div className="min-w-0">
                <h1 className="text-[28px] leading-9 font-medium tracking-[-0.01em]">{view.nav}</h1>
                <p className="mt-1 text-sm text-ink-2">{view.subtitle}</p>
              </div>
              <div className="flex flex-col gap-1.5 sm:items-end">
                <div className="flex flex-wrap items-center gap-3">
                  {summary && (
                    <span className="font-mono text-xs text-ink-3">
                      Day {daysBetween(firstDay, summary.current_day) + 1} of {summary.horizon_days}
                    </span>
                  )}
                  <label htmlFor="current-day" className="sr-only">
                    Current day
                  </label>
                  <div className="flex h-9 items-stretch overflow-hidden rounded-lg border border-line-strong bg-surface">
                    <button
                      type="button"
                      className={STEP}
                      aria-label="Previous day"
                      disabled={runs.running || !lastGood || pickedDay <= firstDay}
                      onClick={() => chooseDay(addDays(pickedDay, -1))}
                    >
                      <ChevronLeft size={16} strokeWidth={1.5} aria-hidden />
                    </button>
                    <div className="relative flex w-44 items-center gap-2 border-x border-line px-3 transition-colors duration-150 hover:bg-canvas has-[:disabled]:opacity-50 has-[:focus-visible]:outline-2 has-[:focus-visible]:-outline-offset-2 has-[:focus-visible]:outline-accent">
                      <CalendarDays size={16} strokeWidth={1.5} className="text-ink-3" aria-hidden />
                      <span className="font-mono text-[13px]">{draftDay || pickedDay || '—'}</span>
                      {(draftDay || pickedDay) && <span className="text-xs text-ink-3">{weekday(draftDay || pickedDay)}</span>}
                      <input
                        id="current-day"
                        type="date"
                        className="absolute inset-0 cursor-pointer opacity-0"
                        min={firstDay}
                        max={lastDay}
                        value={draftDay || pickedDay}
                        disabled={runs.running || !lastGood}
                        onClick={(e) => {
                          try {
                            e.currentTarget.showPicker()
                          } catch {
                            e.currentTarget.focus()
                          }
                        }}
                        onChange={(e) => chooseDay(e.target.value)}
                      />
                    </div>
                    <button
                      type="button"
                      className={STEP}
                      aria-label="Next day"
                      disabled={runs.running || !lastGood || pickedDay >= lastDay}
                      onClick={() => chooseDay(addDays(pickedDay, 1))}
                    >
                      <ChevronRight size={16} strokeWidth={1.5} aria-hidden />
                    </button>
                  </div>
                  <RunButton running={runs.running} onRun={onRun} />
                </div>
                <p className="text-xs text-ink-3">
                  {whatIfs === 0 ? 'No what-if overrides' : `${whatIfs} what-if override${whatIfs === 1 ? '' : 's'}`}
                  {runs.latest && ` · last plan solved in ${runs.latest.result.solver_runtime_sec.toFixed(1)} s`}
                </p>
                {draftOutOfRange && (
                  <p className="text-xs text-bad">
                    Pick a day from {firstDay} to {lastDay}.
                  </p>
                )}
              </div>
            </div>
            {lastGood && (
              <div className="mt-5">
                <Horizon
                  firstDay={firstDay}
                  horizonDays={lastGood.horizon_days}
                  currentDay={lastGood.current_day}
                  lateArrivals={lateArrivals}
                  disabled={runs.running || loading}
                  onPick={chooseDay}
                />
              </div>
            )}
          </div>
        </header>

        <main key={view.id} className="enter mx-auto w-full max-w-[1520px] flex-1 space-y-6 px-4 py-6 sm:px-8">
          {scenariosError && <Notice tone="error" title="Cannot list scenarios">{scenariosError.message}</Notice>}
          {scenarios?.length === 0 && (
            <Notice tone="info" title="No scenarios found">
              Put a folder with the four input workbooks under <code className="font-mono">data/scenarios/</code> and reload.
            </Notice>
          )}
          {loadError && (
            <Notice tone="error" title={requestedDay ? `Cannot load “${scenario}” for ${requestedDay}` : `Cannot load scenario “${scenario}”`} issues={loadError.issues}>
              {loadError.message}
            </Notice>
          )}
          {!summary && !loadError && !scenariosError && scenarios?.length !== 0 && <p className="text-sm text-ink-3">Loading…</p>}
          <RunErrors error={runs.error} />
          {summary && view.id === 'overview' && <Overview summary={summary} runs={runs} />}
          {summary && view.id === 'feed' && <DailyFeed summary={summary} />}
          {summary && view.id === 'schedule' && <Schedule summary={summary} runs={runs} />}
          {summary && view.id === 'what-if' && <WhatIf summary={summary} whatIf={whatIf} onChange={setWhatIf} runs={runs} />}
          {summary && view.id === 'report' && <Report runs={runs} currentDay={summary.current_day} />}
        </main>

        <footer className="px-8 py-4 text-xs text-ink-3 lg:hidden">
          Demo data: a publicly calibrated synthetic TV ODM dataset, per the ecomp2027 rules. Every record is synthetic and
          contains no real company data.
        </footer>
      </div>
    </div>
  )
}
